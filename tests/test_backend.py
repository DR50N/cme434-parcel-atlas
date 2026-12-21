"""End-to-end API checks with Flask's own local test client and no browser account."""
import io
import json
from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from PIL import Image
from rasterio.io import MemoryFile
from atlas.config import TITLE, STUDENT, SUPERVISOR, DEMO, MANUAL, FEATURE_UPLOAD, PUBLIC, LABEL
from atlas.server import create_app, Workspace

HEAD={"X-Atlas-Request":"local"}


def send(client,kind,content,filename="sample.csv"):
    return client.post("/api/validate",headers=HEAD,data={"kind":kind,"file":(io.BytesIO(content),filename)})


def test_status_and_page(client):
    assert client.get("/health").json==dict(app="parcel-atlas-cme434",ok=True,mode="simulation",grid_cells=157631)
    page=client.get("/")
    assert page.status_code==200
    html=page.get_data(as_text=True)
    for phrase in [TITLE,STUDENT,"Supervisor: "+SUPERVISOR,"Simulated prices","licensed valuation expert"]:
        assert phrase in html
    assert "connect-src 'self'" in page.headers["Content-Security-Policy"]
    assert page.headers["Referrer-Policy"]=="no-referrer"
    assert "HttpOnly" in page.headers["Set-Cookie"] and "SameSite=Strict" in page.headers["Set-Cookie"]
    assert client.get("/api/context").json["sources"]["spectral_date"]=="2026-09-09"
    assert client.get("/api/state").headers["Cache-Control"]=="private, no-store"


def test_model_gate(geo,run):
    private=replace(run,summary=dict(run.summary,mode="private"))
    with pytest.raises(RuntimeError,match="local-only"):
        create_app(geo,private)
    local=create_app(geo,private,allow_private=True).test_client()
    header=local.get("/api/template/labels.csv").data.decode("utf-8-sig").strip()
    assert header.split(",")==MANUAL
    r=send(local,"features",(DEMO/"revise_3_simulated.csv").read_bytes())
    assert r.status_code==400 and "Simulated corrections" in r.json["error"]


def test_request_boundary(client,source):
    assert client.post("/api/value",json=source[0]).status_code==403
    for extra in [{"Origin":"https://example.invalid"},{"Sec-Fetch-Site":"cross-site"}]:
        assert client.post("/api/value",headers={**HEAD,**extra},json=source[0]).status_code==403
    q=client.post("/api/value",headers=HEAD,json=source[0])
    assert q.status_code==200 and len(q.json["effects"])==25 and q.json["nearest_m"]<.01
    for body in [{},[],dict(source[0],latitude=0),dict(source[0],longitude=120),dict(source[0],fiyat_tl=-5)]:
        r=client.post("/api/value",headers=HEAD,json=body)
        assert r.status_code==400 and r.json["error"]
    assert client.post("/api/value",headers=HEAD,data="["*2000+"]"*2000,content_type="application/json").status_code==400


@pytest.mark.parametrize("kind",["unit","index","support","terrain","neutral","satellite"])
def test_maps(client,kind):
    r=client.get("/api/layer/"+kind+".png")
    assert r.status_code==200 and r.mimetype=="image/png"
    pic=Image.open(io.BytesIO(r.data))
    assert pic.width==1450 and pic.mode=="RGBA"
    assert pic.getchannel("A").getextrema()==(0,255)


def test_class_partitions(client):
    def mask(group):
        pic=client.get("/api/layer/index.png?group="+group)
        return np.asarray(Image.open(io.BytesIO(pic.data)))[:,:,3]>0
    low,middle,high=[mask(k) for k in ("low","middle","high")]
    assert low.any() and middle.any() and high.any()
    assert not ((low&middle)|(low&high)|(middle&high)).any()
    assert np.array_equal(mask("all"),low|middle|high)
    assert client.get("/api/grid?zone=Ticaret").json["median"]!=client.get("/api/grid").json["median"]
    assert client.get("/api/grid?zone=Tarla").status_code==400


@pytest.mark.parametrize("url",["/api/template/fake.csv","/api/template/features.xlsx","/api/grid?zone=test",
                                "/api/layer/foo.png","/api/layer/unit.png?group=other","/api/export/other"])
def test_unknown_options(client,url):
    r=client.get(url)
    assert r.status_code==400 and r.json["error"]


def test_templates_and_pseudonyms(client,run):
    for kind,fields in [("labels",PUBLIC),("features",FEATURE_UPLOAD)]:
        assert client.get("/api/template/"+kind+".csv").data.decode("utf-8-sig").strip().split(",")==fields
        obj=client.get("/api/template/"+kind+".geojson").json
        assert obj["features"][0]["geometry"]["type"]=="Point"
        assert len(obj["features"][0]["properties"])==len(fields)-2
    info=client.get("/api/state").json
    frame=pd.read_csv(io.BytesIO(client.get("/api/export/points").data))
    assert len(frame)==len(info["points"])==420
    for tab in [frame.columns,info["points"][0]]:
        assert not {"url","ilan_no","kimden","phone","name","collected_on"}.intersection(tab)
    assert frame.version.eq("S01").all() and frame.data_mode.eq("simulation").all()
    assert np.allclose(frame[LABEL],run.data[LABEL])
    assert client.get("/api/export/model").json["winner"]==run.model.name


def test_grid_download(client,geo,run):
    raw=client.get("/api/export/grid").data
    with MemoryFile(raw) as mem,mem.open() as src:
        assert src.transform==geo.transform and src.count==3
        assert src.crs.to_epsg()==32636 and src.tags()["version"]=="S01"
        for i,field in enumerate(["unit","index","weak"],1):
            assert np.allclose(src.read(i)[geo.mask],run.grid[field])


def test_workspace_isolation_and_invalid_stage(client,app):
    other=app.test_client()
    good=send(client,"labels",(DEMO/"add_12_simulated.csv").read_bytes())
    assert good.status_code==200 and good.json["count"]==432
    assert client.get("/api/progress").json["staged"]
    assert not other.get("/api/progress").json["staged"]
    fail=send(client,"labels",b"id,price\n1,2")
    assert fail.status_code==400 and not client.get("/api/progress").json["staged"]
    assert client.post("/api/train",headers=HEAD).status_code==400
    assert client.post("/api/reset",headers=HEAD).json["reset"]
    assert client.get("/api/state").json["summary"]["n"]==420


def test_failed_training_preserves_baseline(geo,run,monkeypatch):
    import threading
    def fail(*a,**k):
        raise RuntimeError("Private data should never be reflected in an error")
    monkeypatch.setattr("atlas.server.build",fail)
    item=Workspace(run)
    item.stage=run.data
    item.busy=True
    lock=threading.Lock()
    lock.acquire()
    item.train(geo,lock)
    assert not item.busy and not lock.locked()
    assert item.active is run and item.progress=="Unchanged"
    assert "Private data" not in item.error


def test_invalid_uploads_do_not_consume_slots(geo,run):
    host=create_app(geo,run)
    slots=host.extensions["atlas_state"]
    for _ in range(10):
        assert send(host.test_client(),"labels",b"malformed").status_code==400
    assert len(slots)==0
    sample=(DEMO/"add_12_simulated.csv").read_bytes()
    clients=[host.test_client() for _ in range(9)]
    for c in clients[:8]:
        assert send(c,"labels",sample).status_code==200
    assert len(slots)==8
    assert send(clients[-1],"labels",sample).status_code==400
    assert not clients[-1].get("/api/progress").json["staged"]
    assert clients[0].post("/api/reset",headers=HEAD).status_code==200
    assert send(clients[-1],"labels",sample).status_code==200
    assert clients[-1].post("/api/validate",headers=HEAD,data={"kind":"labels"}).status_code==400
    assert not clients[-1].get("/api/progress").json["staged"]


def test_hosted_session_and_simulation(geo,run):
    with pytest.raises(RuntimeError,match="generated simulation"):
        create_app(geo,run,allow_private=True,hosted=True)
    private=replace(run,summary=dict(run.summary,mode="private"))
    with pytest.raises(RuntimeError,match="generated simulation"):
        create_app(geo,private,hosted=True)
    host=create_app(geo,run,hosted=True)
    client=host.test_client()
    origin="https://atlas.example.invalid"
    def correct(data):
        return client.post("/api/validate",base_url=origin,headers={**HEAD,"Origin":origin},
                           data={"kind":"features","file":(io.BytesIO(data),"changes.geojson")})
    sample=(DEMO/"revise_3_simulated.geojson").read_bytes()
    assert "session cookies" in correct(sample).json["error"]
    page=client.get("/",base_url=origin)
    assert all(flag in page.headers["Set-Cookie"] for flag in
               ["HttpOnly","Secure","Partitioned","SameSite=None"])
    assert b"directSession" in page.data and b"application server" in page.data
    assert correct(sample.replace(b'"simulation"',b'"field"')).status_code==400
    assert not host.extensions["atlas_state"]
    assert correct(sample).json["changes"]==3
    assert client.get("/api/progress",base_url=origin).json["staged"]
    assert not host.test_client().get("/api/progress",base_url=origin).json["staged"]
    assert client.post("/api/reset",base_url=origin,headers=HEAD).json["reset"]


def test_size_and_duplicate_rejection(client):
    too_big=send(client,"labels",b"n"*3200001)
    assert too_big.status_code==413
    duplicate=send(client,"labels",(DEMO/"simulated_listings.csv").read_bytes())
    assert duplicate.status_code==400 and "already" in duplicate.json["error"]
    client.post("/api/reset",headers=HEAD)
