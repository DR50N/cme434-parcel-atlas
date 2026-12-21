"""Offline Flask application. All web operations use only local files and memory."""
from __future__ import annotations
from collections import OrderedDict
import io
import json
import logging
from pathlib import Path
import secrets
import threading
import time

import numpy as np
import pandas as pd
from flask import Flask, Response, jsonify, request, send_file, session, render_template
from rasterio.io import MemoryFile
from werkzeug.exceptions import HTTPException

from .config import (CRS, DEFAULT_PROFILE, DEMO, DEEDS, FEATURES, FEATURE_UPLOAD, LABEL, LAYERS, MANUAL, OUT,
                     PRETTY, PUBLIC, ROOT, SPATIAL, STUDENT, SUPERVISOR, TITLE, ZONES)
from .cartography import Cartography, SCREEN_COLORS, CUTS, LISA, SUPPORT, RELIEF, ELEV_CUTS
from .geo import Geography
from .intake import Invalid, apply_features, clean_listings, one_of, read_table
from .pipeline import build, reopen
from .valuation import compare_site, layer_values, surface
from .map_readout import GridReadout, context_features, distribution


def csv_download(df,name):
    return Response(df.to_csv(index=False).encode("utf-8-sig"),mimetype="text/csv",
                    headers={"Content-Disposition":f'attachment; filename="{name}.csv"'})


def json_table(df):
    return json.loads(df.to_json(orient="records",double_precision=8,force_ascii=False))


def listing_table(run):
    # Deliberate allow-list. No original identifier, advertisement URL or seller data.
    keys=["sample_id","ilan_tarihi","longitude","latitude","area_m2","imar_durumu","fiyat_tl",
          "emsal","gabari_m","tapu_durumu",LABEL,"oof_tl_m2","gap_pct","verdict","fold","lisa",
          "local_q","preference","rank_lo","rank_hi","road_m","slope_deg","town_m","elevation_m",
          "school_m","hospital_m","transit_m","dem_edge","feature_source"]
    return run.listings[keys].copy()


class Workspace:
    def __init__(self,base):
        self.active=base
        self.previous=None
        self.stage=None
        self.progress="Ready"
        self.error=None
        self.busy=False
        self.stamp=time.monotonic()
        self.lock=threading.RLock()
        self.grids=OrderedDict()
        self.images=OrderedDict()
        self.revision=0

    def get_grid(self,geo,zone):
        with self.lock:
            if zone==self.active.grid["profile"]["imar_durumu"]:
                return self.active.grid
            if zone not in self.active.model.levels["imar_durumu"]:
                raise Invalid("This zoning class was absent from training. Select an observed class.")
            if zone not in self.grids:
                self.grids[zone]=surface(geo,self.active.model,self.active.data,zone)
                if len(self.grids)>2:
                    self.grids.popitem(last=False)
            return self.grids[zone]

    def train(self,geo,model_lock):
        try:
            def log_step(msg):
                with self.lock:
                    self.progress=msg
            old=self.active
            run=build(geo,self.stage,old.summary["mode"],old.summary["version_no"]+1,progress=log_step)
            with self.lock:
                self.previous=old.summary
                self.active=run
                self.grids.clear()
                self.images.clear()
                self.stage=None
                self.progress="Updated"
                self.revision+=1
        except Exception as e:
            logging.error("Update stopped (%s). No submitted values were logged.",type(e).__name__)
            self.error=str(e) if isinstance(e,Invalid) else "Update failed. The last verified model is still active."
            self.progress="Unchanged"
        finally:
            with self.lock:
                self.busy=False
            model_lock.release()


def create_app(geo=None,base=None,allow_private=False,*,hosted=False):
    geo=geo or Geography()
    base=base or reopen(geo,OUT/"simulation")
    if hosted and (allow_private or base.summary["mode"]!="simulation"):
        raise RuntimeError("Hosting is restricted to the generated simulation.")
    if base.summary["mode"]=="private" and not allow_private:
        raise RuntimeError("Private reports are local-only. Use the explicit local launcher.")
    # Supplemental checks belong only to the exact batch run that generated them.
    extra=base.folder/"course"/"buffered_check.json" if base.folder else None
    if extra and extra.is_file():
        result=json.loads(extra.read_text(encoding="utf8"))
        if all(result.get(k)==base.summary[k] for k in ("mode","version","input_digest")):
            base.summary["buffered"]=result
    art=Cartography(geo)
    view=GridReadout(geo)
    surrounds=context_features(geo)
    app=Flask(__name__,template_folder=str(ROOT/"templates"),static_folder=str(ROOT/"static"))
    app.config.update(SECRET_KEY=secrets.token_bytes(32),MAX_CONTENT_LENGTH=3_200_000,
                      SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Strict",MAX_FORM_PARTS=6)
    if hosted:
        # The Space runs behind HTTPS. Separate embedded and direct sessions where supported.
        app.config.update(SESSION_COOKIE_SECURE=True,SESSION_COOKIE_PARTITIONED=True,
                          SESSION_COOKIE_SAMESITE="None")
    app.json.ensure_ascii=False
    workspaces={}
    registry_lock=threading.Lock()
    training=threading.Lock()
    shared=Workspace(base)
    app.extensions["atlas_state"]=workspaces

    def workspace():
        key=session.get("atlas")
        if not key:
            key=secrets.token_urlsafe(18)
            session["atlas"]=key
        with registry_lock:
            now=time.monotonic()
            for sid in list(workspaces):
                if now-workspaces[sid].stamp>7200 and not workspaces[sid].busy:
                    del workspaces[sid]
            state=workspaces.get(key,shared)
            state.stamp=now
            return state

    @app.before_request
    def check_request():
        if request.method=="POST":
            if request.headers.get("X-Atlas-Request")!="local":
                return jsonify(error="Use the form inside Parcel Atlas."),403
            if request.headers.get("Sec-Fetch-Site","same-origin") not in ("same-origin","none"):
                return jsonify(error="Cross-site updates are disabled."),403
            if request.headers.get("Origin") and request.headers["Origin"].rstrip("/")!=request.host_url.rstrip("/"):
                # Accept HTTPS termination by the host when the authority is unchanged.
                if request.headers["Origin"].rstrip("/")!="https://"+request.host:
                    return jsonify(error="Request came from another origin."),403

    @app.after_request
    def protect(resp):
        resp.headers["X-Content-Type-Options"]="nosniff"
        resp.headers["Referrer-Policy"]="no-referrer"
        resp.headers["Content-Security-Policy"]=(
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'self' https://huggingface.co")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"]="private, no-store"
        return resp

    @app.errorhandler(Invalid)
    def invalid(e):
        return jsonify(error=str(e)),400

    @app.errorhandler(HTTPException)
    def http_error(e):
        return jsonify(error="Maximum file size is 3 MB." if e.code==413 else e.name),e.code

    @app.errorhandler(Exception)
    def safe_error(e):
        logging.error("Server error (%s). Details withheld from response.",type(e).__name__)
        return jsonify(error="The local operation failed. No new model was activated."),500

    @app.get("/")
    def main():
        workspace()
        return render_template("index.html",title=TITLE,student=STUDENT,supervisor=SUPERVISOR,
                               simulated=base.summary["mode"]=="simulation",hosted=hosted)

    @app.get("/health")
    def health():
        return jsonify(app="parcel-atlas-cme434",ok=True,mode=base.summary["mode"],grid_cells=int(geo.mask.sum()))

    @app.get("/api/context")
    def context():
        return jsonify(border=art.border,towns=art.towns,context=art.context,bounds=art.leaflet_bounds,
                       palette=SCREEN_COLORS,cuts=CUTS,lisa=LISA,support=SUPPORT,relief=RELIEF,elevCuts=ELEV_CUTS,
                       default=DEFAULT_PROFILE,zones=ZONES,deeds=DEEDS,
                       sources={k:v for k,v in geo.sources.items() if k!="inputs"},names=PRETTY)

    @app.get("/api/cartography")
    def cartography():
        return jsonify(surrounds)

    @app.get("/api/state")
    def state_view():
        state=workspace()
        with state.lock:
            run=state.active
            return jsonify(summary=run.summary,points=json_table(listing_table(run)),
                           levels=run.model.levels,previous=state.previous,revision=state.revision)

    @app.post("/api/value")
    def value():
        try:
            obj=request.get_json(silent=True)
        except (RecursionError, ValueError):
            raise Invalid("Use the standard flat parcel form.") from None
        if not isinstance(obj,dict):
            raise Invalid("Supply a location and parcel attributes.")
        run=workspace().active
        return jsonify(compare_site(geo,run.model,run.data,obj))

    def selected_grid(state):
        zone=one_of(request.args.get("zone","Konut"),"Zoning",ZONES)
        return state.get_grid(geo,zone)

    from .display import register_display
    register_display(app,geo,workspace,selected_grid)

    @app.post("/api/probe")
    def probe():
        obj=request.get_json(silent=True)
        if not isinstance(obj,dict):
            raise Invalid("Provide longitude and latitude.")
        state=workspace()
        with state.lock:
            grid=selected_grid(state)
            return jsonify(view.inspect(obj,grid,state.active.summary["version"]))

    @app.get("/api/grid")
    def grid_meta():
        state=workspace()
        grid=selected_grid(state)
        return jsonify(median=grid["median"],profile=grid["profile"],size=len(grid["unit"]),
                       counts=distribution(grid),limited_n=int(np.count_nonzero(grid["weak"])),
                       limited_pct=float(grid["weak"].mean()*100),low=float(grid["unit"].min()),
                       high=float(grid["unit"].max()))

    @app.get("/api/layer/<kind>.png")
    def layer(kind):
        if kind in ("terrain","satellite","neutral"):
            return Response(art.background(kind),mimetype="image/png")
        if kind not in ("index","unit","support"):
            raise Invalid("Unknown surface.")
        group=one_of(request.args.get("group","all"),"Value class",["all","low","middle","high"])
        state=workspace()
        with state.lock:
            grid=selected_grid(state)
            key=(grid["profile"]["imar_durumu"],"value" if kind!="support" else "support",group)
            if key not in state.images:
                state.images[key]=art.overlay(grid,kind,group,SCREEN_COLORS)
                if len(state.images)>5:
                    state.images.popitem(last=False)
            return Response(state.images[key],mimetype="image/png")

    @app.get("/api/export/<kind>")
    def export(kind):
        state=workspace()
        run=state.active
        stem=f'parcel_atlas_{run.summary["mode"]}_{run.summary["version"]}'
        if kind=="points":
            result=listing_table(run)
            result.insert(0,"data_mode",run.summary["mode"])
            result.insert(1,"version",run.summary["version"])
            return csv_download(result,stem+"_estimates")
        if kind=="model":
            return Response(json.dumps(run.summary,ensure_ascii=False,indent=2),mimetype="application/json",
                            headers={"Content-Disposition":f'attachment; filename="{stem}_metrics.json"'})
        if kind=="grid":
            with state.lock:
                grid=selected_grid(state)
                with MemoryFile() as mem:
                    with mem.open(driver="GTiff",width=geo.shape[1],height=geo.shape[0],count=3,crs=CRS,
                                  transform=geo.transform,dtype="float32",nodata=-9999,compress="deflate") as tif:
                        for i,key in enumerate(["unit","index","weak"],1):
                            tif.write(layer_values(geo,grid[key],-9999),i)
                            tif.set_band_description(i,["tl_m2","index100","limited_support"][i-1])
                        tif.update_tags(version=state.active.summary["version"],mode=state.active.summary["mode"],
                                      median=grid["median"],profile=json.dumps(grid["profile"],ensure_ascii=False))
                    return Response(mem.read(),mimetype="image/tiff",
                                headers={"Content-Disposition":f'attachment; filename="{stem}_grid.tif"'})
        raise Invalid("Unknown export.")

    @app.get("/api/template/<kind>.<ext>")
    def template(kind,ext):
        if ext not in ("geojson","csv") or kind not in ("labels","features"):
            raise Invalid("Unknown template.")
        fields=(MANUAL if base.summary["mode"]=="private" else PUBLIC) if kind=="labels" else FEATURE_UPLOAD
        if request.args.get("sample")=="1" and base.summary["mode"]=="simulation":
            file="add_12_simulated" if kind=="labels" else "revise_3_simulated"
            return send_file(DEMO/f"{file}.{ext}",as_attachment=True)
        if ext=="csv":
            return csv_download(pd.DataFrame(columns=fields),kind+"_template")
        obj={"type":"FeatureCollection","features":[{"type":"Feature",
            "geometry":{"type":"Point","coordinates":[None,None]},
            "properties":{k:None for k in fields if k not in ("latitude","longitude")}}]}
        return Response(json.dumps(obj,indent=2),mimetype="application/geo+json",
                        headers={"Content-Disposition":f'attachment; filename="{kind}_template.geojson"'})

    @app.post("/api/validate")
    def validate():
        if hosted and not session.get("atlas"):
            raise Invalid("Open Parcel Atlas in its own tab and allow session cookies before uploading.")
        current=workspace()
        # Work on a disposable object until the first valid upload. Never stage on the shared view.
        state=Workspace(base) if current is shared else current
        with state.lock:
            if state.busy:
                raise Invalid("A model is currently training.")
            state.stage=None
            state.error=None
            kind=one_of(request.form.get("kind"),"Input type",["labels","features"])
            upload=request.files.get("file")
            if upload is None or not upload.filename:
                raise Invalid("Select a CSV or GeoJSON file.")
            active=state.active.data
            private=state.active.summary["mode"]=="private"
            rows=read_table(upload.read(),Path(upload.filename).suffix.lower()[1:],
                            (MANUAL if private else PUBLIC) if kind=="labels" else FEATURE_UPLOAD)
            if kind=="labels":
                if len(active)+len(rows)>2000:
                    raise Invalid("Session limit is 2,000 records. Use the local batch pipeline for larger files.")
                addition=clean_listings(rows,geo,private=private,existing=active)
                stage=pd.concat([active,addition],ignore_index=True)
                if private:
                    if stage.ilan_no.duplicated().any() or stage.url.duplicated().any():
                        raise Invalid("The listing number or reference has already been used.")
                    dates=pd.to_datetime(stage.collected_on)
                    if (dates.max()-dates.min()).days>62:
                        raise Invalid("The combined private cohort exceeds the 62-day study window.")
            else:
                if hosted and any(r["method"]!="simulation" for r in rows):
                    raise Invalid("Use only simulated feature updates with method set to simulation.")
                if state.active.summary["mode"]=="private" and any(r["method"]=="simulation" for r in rows):
                    raise Invalid("Simulated corrections cannot enter a private run.")
                stage=apply_features(rows,active,geo)
            with registry_lock:
                key=session["atlas"]
                if workspaces.get(key,shared) is not current:
                    raise Invalid("Your session changed during validation. Reload and try again.")
                if current is shared and len(workspaces)>=8:
                    raise Invalid("All update slots are in use. Try again later.")
                state.stage=stage
                state.progress="Validated"
                workspaces[key]=state
            return jsonify(changes=len(rows),count=len(stage),previous=len(active),kind=kind)

    @app.post("/api/train")
    def train():
        state=workspace()
        with state.lock:
            if state.stage is None or state.busy:
                raise Invalid("Validate a new input file before starting a training run.")
            if not training.acquire(blocking=False):
                raise Invalid("Another update is running. Try again when it finishes.")
            state.busy=True
            state.progress="Preparing training blocks"
            state.error=None
            threading.Thread(target=state.train,args=(geo,training),daemon=True).start()
        return jsonify(started=True),202

    @app.get("/api/progress")
    def progress():
        state=workspace()
        with state.lock:
            return jsonify(busy=state.busy,status=state.progress,error=state.error,staged=state.stage is not None,
                           version=state.active.summary["version"])

    @app.post("/api/reset")
    def reset():
        state=workspace()
        with state.lock,registry_lock:
            if state.busy:
                raise Invalid("Wait until the current update finishes.")
            workspaces.pop(session.get("atlas"),None)
        return jsonify(reset=True)
    return app
