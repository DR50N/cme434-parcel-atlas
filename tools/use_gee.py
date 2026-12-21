"""Validate two Earth Engine exports and assemble a separate local layer bundle.
There is deliberately no network client here. Keep GEE evidence with the private field report.
"""
import argparse
from pathlib import Path
import shutil
import json
import hashlib
import numpy as np
import rasterio as rio
from scipy import ndimage as ndi
from .prepare_layers import TRANS, TRANS40, fill, save_tif, jsonout
from atlas.config import RASTER, LAYERS
from atlas.geo import Geography

RAW=["B02","B03","B04","B08","B11","B12","SCL"]
INDEX=["ndvi","ndbi","mndwi","nbr","bsi"]


def bands(file,names):
    with rio.open(file) as src:
        if src.crs is None or src.crs.to_epsg()!=32636 or not src.transform.almost_equals(TRANS40):
            raise ValueError("Export must use the unchanged 40 m UTM 36N grid and origin from gee/karabuk.js")
        if src.shape!=(2200,2250) or src.count!=len(names):
            raise ValueError("Incorrect array shape or band count. Use the two complete exports.")
        if any(src.descriptions) and list(src.descriptions)!=names:
            raise ValueError("Unexpected band names. Do not rename or reorder GEE layers.")
        return src.read().astype("float32")


def use(raw,means,destination):
    if destination.exists():
        raise FileExistsError("Choose a new directory to keep the original layers intact.")
    b,g,r,n,s,t,scl=bands(raw,RAW)
    indices=bands(means,INDEX)
    good=np.isin(scl,[2,4,5,6,7])&((r+g+b)>0)&((n+s+t)>0)
    if good.mean()<.95 or np.median(r[good])>1000 or np.median(n[good])<800:
        raise ValueError("Check spectral coverage and reflectance scaling.")
    if not np.isfinite(indices).all():
        raise ValueError("Unexpected invalid index values. Use -9999 for masked data.")
    with rio.open(LAYERS/"features.tif") as src:
        packed=dict(zip(src.descriptions,src.read()))
    controls={}
    for name,a in zip(INDEX,indices):
        valid=a!=-9999
        if valid.mean()<.95 or (np.abs(a[valid])>1.001).any():
            raise ValueError(f"Check range and coverage of {name}")
        mean=fill(a,valid).reshape(1100,2,1125,2).mean(axis=(1,3))
        base=packed[name]/RASTER[name]
        # The comparison detects accidental band swaps and misregistration, not provenance.
        corr=float(np.corrcoef(mean.ravel(),base.ravel())[0,1])
        if not np.isfinite(corr) or corr<.70:
            raise ValueError(f"Unexpected alignment of {name} with the independent image. Inspect the exports.")
        controls[name]=dict(correlation=corr,mae=float(np.mean(np.abs(mean-base))))
        packed[name]=np.rint(mean*RASTER[name]).astype("int16")
    destination.mkdir(parents=True)
    for f in ["access.gpkg","boundary.geojson","context.geojson","locator.geojson","dem_valid.tif","towns.geojson"]:
        shutil.copy2(LAYERS/f,destination/f)
    rgb={k:np.rint(255*np.clip(fill(a,good)/2500,0,1)**.62) for k,a in zip(["Red","Green","Blue"],(r,g,b))}
    save_tif(destination/"sentinel_rgb.tif",rgb,TRANS40,"uint8",date="2026-09-09",source="GEE user export")
    save_tif(destination/"features.tif",packed,TRANS,"int16",multipliers=json.dumps(RASTER),source="GEE optical means, ESA WorldCover, Copernicus GLO-30 DSM")
    meta=json.loads((LAYERS/"sources.json").read_bytes())
    meta.update(sentinel_source="Earth Engine user export",stack="user_gee",gee_qa=controls,
                optical_valid_fraction=float(good.mean()),coverage_scope="40 m frame",
                verification="User-supplied. Confirm provenance against the Code Editor and task record.")
    meta["inputs"].update({key:hashlib.sha256(p.read_bytes()).hexdigest() for key,p in
        [("gee_sentinel",raw),("gee_means",means)]})
    jsonout(destination/"sources.json",meta)
    Geography(destination).save_grid()


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("raw",type=Path)
    p.add_argument("means",type=Path)
    p.add_argument("destination",type=Path)
    args=p.parse_args()
    use(args.raw,args.means,args.destination)
