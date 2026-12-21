"""Run the valuation workflow, save the review bundle and reopen it without loading executable pickles."""
from __future__ import annotations
import argparse
from dataclasses import dataclass
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio

from .config import (DEMO, OUT, LAYERS, CRS, DEFAULT_PROFILE, FEATURES, LABEL, PUBLIC, SPATIAL, ATTRS, SEED)
from .geo import Geography, digest_files
from .intake import clean_listings, manual_table, read_table, Invalid
from .model import fit_spatial, Predictor, estimator, matrix, medians, fill, NUMERIC, CATEGORIES
from .spatial import global_moran, local_moran, weight_scores
from .valuation import verdict, surface, layer_values


@dataclass
class Run:
    data: pd.DataFrame
    listings: pd.DataFrame
    model: Predictor
    summary: dict
    grid: dict
    folder: Path | None


def write_json(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf8")


def simulation(geo):
    rows=read_table((DEMO/"simulated_listings.csv").read_bytes(),"csv",PUBLIC)
    return clean_listings(rows,geo)


def save_points(df,folder):
    # Full, unshortened attributes stay in GPKG and CSV. SHP has a ten-character field limit.
    g=gpd.GeoDataFrame(df.copy(),geometry=gpd.points_from_xy(df.x,df.y),crs=CRS)
    g.to_file(folder/"value_points.gpkg",layer="value_points",driver="GPKG",index=False)
    g.to_crs(4326).to_file(folder/"value_points.geojson",driver="GeoJSON",COORDINATE_PRECISION=8,index=False)
    names={}
    for i,key in enumerate(df.columns,1):
        names[key]=key if len(key)<=10 else f"c{i:02d}_{key[:6]}"
    if len(set(names.values()))!=len(names):
        raise RuntimeError("Duplicate shapefile aliases")
    # Do not truncate long reference URLs. Split to lossless UTF-8 chunks for the private DBF.
    short=g.rename(columns=names).copy()
    if "url" in short and short.url.map(lambda x:len(x.encode("utf8"))).max()>240:
        def parts(s):
            chunks=[""]
            for ch in s:
                if len((chunks[-1]+ch).encode("utf8"))>240:
                    chunks.append("")
                chunks[-1]+=ch
            return chunks
        pieces=short.pop("url").map(parts)
        names["url"]=[]
        for j in range(pieces.map(len).max()):
            col=f"url_{j+1:02d}"
            names["url"].append(col)
            short[col]=pieces.map(lambda arr:arr[j] if j<len(arr) else "")
    short.to_file(folder/"value_points.shp",driver="ESRI Shapefile",encoding="UTF-8",index=False)
    write_json(folder/"shapefile_fields.json",names)
    df.to_csv(folder/"value_points.csv",index=False)
    lead=[k for k in ["ilan_no","sample_id","latitude","longitude","x","y",LABEL] if k in df]
    df[lead+FEATURES].to_csv(folder/"regression_dataset.csv",index=False)
    for file in ["value_points.gpkg","value_points.shp","value_points.geojson"]:
        back=gpd.read_file(folder/file).to_crs(CRS)
        if len(back)!=len(g) or float(back.geometry.distance(g.geometry).max())>.02:
            raise RuntimeError(f"Failed coordinate round trip for {file}")


def save_grid(geo,grid,folder,summary):
    bands={"tl_m2":grid["unit"],"index100":grid["index"],"nearest_m":grid["nearest_m"],
           "outside_training_count":grid["flags"],"limited_support":grid["weak"]}
    for name,items in [("valuation",bands),("price_index",{"index100":grid["index"]})]:
        with rio.open(folder/f"{name}.tif","w",driver="GTiff",height=geo.shape[0],width=geo.shape[1],
                      count=len(items),dtype="float32",transform=geo.transform,crs=CRS,nodata=-9999.,
                      tiled=True,compress="DEFLATE",predictor=3) as dst:
            for i,(field,vals) in enumerate(items.items(),1):
                dst.write(layer_values(geo,vals,-9999.),i)
                dst.set_band_description(i,field)
            dst.update_tags(version=summary["version"],data_mode=summary["mode"],
                            reference=json.dumps(grid["profile"],ensure_ascii=False),
                            median_tl_m2=grid["median"],model=summary["winner"])


def build(geo, df, mode="simulation", version=1, folder=None, progress=print, *, include_ridge=False):
    if mode not in ("simulation","private","exploratory"):
        raise Invalid("Unknown data mode.")
    if mode=="private" and len(df)<300:
        raise Invalid("Do not present an undersized private cohort as a course result.")
    df=df.reset_index(drop=True).copy()
    prefix="S" if mode=="simulation" else "P"
    df["sample_id"]=[f"{prefix}{i:04}" for i in range(1,len(df)+1)]
    df["data_mode"]=mode
    model,info,cv,tuning=fit_spatial(df,progress,include_ridge=include_ridge)
    progress("Calculating global and local Moran statistics")
    xy=df[["x","y"]].to_numpy()
    y=df[LABEL].to_numpy()
    local=local_moran(y,xy)
    chosen=cv[info["winner"]].to_numpy()
    errors=y-chosen
    effects=model.explain(df)
    info.update(version=f"{prefix}{version:02d}",version_no=version,mode=mode,
                created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                geo_hash=geo.hash, dates=[df.ilan_tarihi.min(),df.ilan_tarihi.max()],
                collection_period=([df.collected_on.min(),df.collected_on.max()] if "collected_on" in df else None),
                moran=global_moran(y,xy),sensitivity=[global_moran(y,xy,k=k) for k in (4,12)],
                residual_moran=global_moran(errors,xy) if np.std(errors)>1e-8 else None,
                lisa=local.lisa.value_counts().to_dict(),seed=SEED,
                shap=effects[FEATURES].abs().mean().sort_values(ascending=False).to_dict(),
                shap_max_error=float(np.max(np.abs(effects.base_tl_m2+effects[FEATURES].sum(axis=1)-effects.raw_tl_m2))))
    result=df.assign(block=cv.block,fold=cv.fold,oof_tl_m2=chosen,
                     fitted_tl_m2=model.predict(df), residual_tl_m2=errors,gap_pct=100*(y/chosen-1))
    result["verdict"]=verdict(result.gap_pct)
    result=pd.concat([result,local,weight_scores(result)],axis=1)
    progress("Predicting the province and normalising its median to 100")
    grid=surface(geo,model,df)
    info["grid"]={"n":len(grid["unit"]),"step":geo.side,"profile":grid["profile"],"median":grid["median"],
                  "limited_pct":float(100*np.mean(grid["weak"])),"weak_n":int(np.sum(grid["weak"])),
                  "range":[float(np.min(grid["unit"])),float(np.max(grid["unit"]))],
                  "quantiles":np.quantile(grid["unit"],[.2,.4,.6,.8]).tolist()}
    info["flags"]=result.verdict.value_counts().to_dict()
    if folder is not None:
        folder=Path(folder)
        if folder.exists() and any(folder.iterdir()):
            raise Invalid("The output folder is not empty. Choose a new folder to protect previous runs.")
        folder.mkdir(exist_ok=True,parents=True)
        progress("Exporting the point layers, rasters and audit tables")
        df.to_csv(folder/"model_input.csv",index=False)
        effects.insert(0,"sample_id",df.sample_id)
        effects.to_csv(folder/"shap_values.csv",index=False)
        cv.insert(0,"sample_id",df.sample_id)
        cv.to_csv(folder/"out_of_fold.csv",index=False)
        pd.DataFrame(info["comparison"]).to_csv(folder/"model_comparison.csv",index=False)
        pd.DataFrame(info["folds"]).to_csv(folder/"fold_scores.csv",index=False)
        tuning.to_csv(folder/"tuning.csv",index=False)
        save_points(result,folder)
        save_grid(geo,grid,folder,info)
        if model.name=="XGBoost":
            model.model.save_model(folder/"booster.json")
        elif model.name=="LightGBM":
            model.model.booster_.save_model(str(folder/"booster.txt"))
        write_json(folder/"model_spec.json",dict(name=model.name,params=info["parameters"],numeric=NUMERIC,
                   levels=CATEGORIES,medians=model.missing.tolist(),random_state=SEED))
        if mode=="private":
            result[["sample_id","ilan_no","url","ilan_tarihi","collected_on","location_method","accuracy_m"]].to_csv(
                folder/"private_appendix_NEVER_PUBLISH.csv",index=False)
        info["input_digest"]=digest_files([folder/"model_input.csv",folder/"value_points.csv",folder/"valuation.tif"])
        write_json(folder/"metrics.json",info)
    return Run(df,result,model,info,grid,folder)


def reopen(geo,folder):
    folder=Path(folder)
    info=json.loads((folder/"metrics.json").read_text(encoding="utf8"))
    if geo.hash!=info["geo_hash"] or geo.side!=info["grid"]["step"]:
        raise Invalid("Layer version changed. Build a new model before serving it.")
    if info["input_digest"]!=digest_files([folder/"model_input.csv",folder/"value_points.csv",folder/"valuation.tif"]):
        raise Invalid("The input table or valuation outputs have changed. Rebuild a new version.")
    def read(name):
        return pd.read_csv(folder/name,float_precision="round_trip",dtype={"ilan_no":"string"})
    df=read("model_input.csv")
    result=read("value_points.csv")
    # Deterministic reconstruction from numeric observations avoids unsafe pickle loading.
    x=matrix(df)
    m=medians(x)
    model=estimator(info["winner"],info["parameters"]).fit(fill(x,m),df[LABEL].to_numpy())
    pred=Predictor(info["winner"],model,m,{k:list(df[k].unique()) for k in CATEGORIES},
        {k:(df[k].min(),df[k].max()) for k in NUMERIC if df[k].notna().any()})
    if not np.allclose(pred.predict(df),result.fitted_tl_m2,rtol=2e-5,atol=.02):
        raise Invalid("Refit differs from stored predictions. Check the locked dependencies and rebuild.")
    with rio.open(folder/"valuation.tif") as src:
        if src.transform!=geo.transform or src.crs.to_epsg()!=CRS or src.shape!=geo.shape:
            raise Invalid("Prediction raster and study area are misaligned.")
        unit,index,dist,flags,weak=src.read()[:,geo.mask]
    grid=dict(unit=unit,index=index,nearest_m=dist,flags=flags,weak=weak.astype(bool),
              median=info["grid"]["median"],profile=info["grid"]["profile"])
    return Run(df,result,pred,info,grid,folder)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--simulation",action="store_true")
    group.add_argument("--private-csv",type=Path)
    parser.add_argument("--layers",type=Path,default=LAYERS)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--manual-origin-confirmed",action="store_true")
    args=parser.parse_args()
    geo=Geography(args.layers)
    if args.simulation:
        data=simulation(geo)
        mode="simulation"
        folder=args.output or OUT/"simulation"
    else:
        if not args.manual_origin_confirmed:
            parser.error("Review the private file and confirm manual collection with --manual-origin-confirmed.")
        if not args.output or args.output.resolve().is_relative_to(OUT.parent.resolve()):
            parser.error("Use --output with a NEW private folder outside the repository.")
        mode="private"
        folder=args.output
        data=manual_table(args.private_csv,geo)
    if folder.exists() and any(folder.iterdir()):
        parser.error("Choose a new output folder. Existing runs are preserved.")
    run=build(geo,data,mode,folder=folder)
    print(run.summary["version"],run.summary["winner"],run.summary["grid"])


if __name__=="__main__":
    main()
