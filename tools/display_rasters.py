"""Optional one-time geographic data preparation. This does not write to any analysis file.
Read only the 9 Sep 2026 Sentinel-2A true-colour image and GLO-30 public DEM for the map.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import time

import geopandas as gpd
import numpy as np
import rasterio as rio
from rasterio.transform import from_origin
from rasterio.features import geometry_mask
from rasterio.enums import Resampling
from rasterio.warp import reproject

from atlas.config import LAYERS, CRS
from tools.acquire_sentinel import BASE,TILES

LEFT,TOP,SIDE=421000,4608000,96000
COP="https://copernicus-dem-30m.s3.amazonaws.com"
SOURCES={}
for lat in [40,41]:
    for lon in [32,33]:
        code=f"Copernicus_DSM_COG_10_N{lat}_00_E0{lon}_00_DEM"
        SOURCES[code]=f"{COP}/{code}/{code}.tif"
for tile in TILES:
    code=f"S2A_{tile}_20260909_{int(tile[3]=='W')}_L2A"
    SOURCES[code]=f"{BASE}/{tile[-2:]}/2026/9/{code}/TCI.tif"


def acquire(key,stage):
    optical=key.startswith("S2A")
    url=SOURCES[key]
    pitch=10 if optical else 30
    size=SIDE//pitch
    target=stage/(key+".npz")
    if target.exists(): return
    transform=from_origin(LEFT,TOP,pitch,pitch)
    for i in range(3):
        try:
            with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_TIMEOUT="100",
                         GDAL_HTTP_MAX_RETRY="3",GDAL_HTTP_RETRY_DELAY="3",GDAL_NUM_THREADS="2",
                         CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",VSI_CACHE="FALSE"):
                with rio.open(url) as src:
                    if optical:
                        if src.count!=3 or src.crs.to_epsg()!=CRS or src.res!=(10.,10.):
                            raise ValueError("Source RGB layout changed.")
                        col,row=~transform*(src.transform.c,src.transform.f)
                        if abs(col-round(col))+abs(row-round(row))>1e-6: raise ValueError("Unaligned optical image.")
                        col,row=round(col),round(row)
                        dx,dy=max(0,col),max(0,row)
                        x,y=max(0,-col),max(0,-row)
                        w,h=min(size-dx,src.width-x),min(size-dy,src.height-y)
                        block=src.read(window=rio.windows.Window(x,y,w,h))
                    else:
                        if src.count!=1 or src.crs.to_epsg()!=4326 or np.max(src.res)>1./3599:
                            raise ValueError("Source DSM layout changed.")
                        block=np.full((size,size),-9999.,dtype="float32")
                        reproject(rio.band(src,1),block,dst_transform=transform,dst_crs=CRS,
                                  dst_nodata=-9999.,resampling=Resampling.bilinear,num_threads=2)
                        dx=dy=0
                    info=dict(url=url,crs=src.crs.to_string(),res=src.res,source_shape=src.shape,
                              sha256_of_read_window=hashlib.sha256(np.ascontiguousarray(block)).hexdigest())
                    if not (block>0).any(): raise ValueError(f"Empty source window {key}")
            np.savez_compressed(target,data=block,x=dx,y=dy,meta=json.dumps(info))
            print(key,block.shape,info["res"],flush=True)
            return
        except (OSError,rio.errors.RasterioError) as e:
            if i==2: raise
            print("Retry",key,str(e)[:160],flush=True)
            time.sleep(3)


def build(stage,dest,optical):
    pitch=10 if optical else 30
    size=SIDE//pitch
    name="rgb" if optical else "surface"
    path=dest/(name+".tif")
    if path.exists() or dest.resolve()==LAYERS.resolve():
        raise FileExistsError("Choose a fresh display destination.")
    dest.mkdir(exist_ok=True,parents=True)
    keys=[k for k in SOURCES if k.startswith("S2A")==optical]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda k:acquire(k,stage),keys))
    info={"projection":"EPSG:32636","pitch_m":pitch,"extent_wsen":[LEFT,TOP-SIDE,LEFT+SIDE,TOP],"sources":{}}
    transform=from_origin(LEFT,TOP,pitch,pitch)
    data=np.zeros((3 if optical else 1,size,size),dtype="uint8" if optical else "int16")
    if not optical: data.fill(-32768)
    for key in reversed(keys):
        with np.load(stage/(key+".npz")) as stored:
            a=stored["data"];x=int(stored["x"]);y=int(stored["y"])
            info["sources"][key]=json.loads(str(stored["meta"]))
            if optical:
                dst=data[:,y:y+a.shape[1],x:x+a.shape[2]]
                np.copyto(dst,a,where=(a.max(0)>0)[None])
            else:
                np.copyto(data[0],np.rint(10*a).astype("int16"),where=a!=-9999.)
    valid=(data.max(0)>0) if optical else data[0]!=-32768
    area=gpd.read_file(LAYERS/"boundary.geojson").to_crs(CRS).geometry.iloc[0]
    inside=geometry_mask([area],(size,size),transform,invert=True)
    if optical:
        # A black true-colour pixel can be a dark surface. Check the source classification.
        # Keep the measured RGB value. Do not fill it with a neighbour.
        black=np.argwhere(~valid)
        info["black_pixels_checked"]=int(len(black))
        info["black_inside"]=int((inside&~valid).sum())
        if len(black)>100: raise ValueError("Unexpected TCI data gap. Check the datatake.")
        positions=[transform*(int(c)+.5,int(r)+.5) for r,c in black]
        codes=np.zeros(len(positions),dtype="int16")
        for key in keys:
            if not positions: break
            with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY="2"):
                with rio.open(SOURCES[key].replace("TCI.tif","SCL.tif")) as src:
                    codes=np.maximum(codes,np.array([v[0] for v in src.sample(positions)]))
        info["scl_at_black_pixels"]=codes.tolist()
        if len(black): valid[black[:,0],black[:,1]]=codes>0
    info.update(inside=int(inside.sum()),uncovered_inside=int((inside&~valid).sum()),
                uncovered_all=int((~valid).sum()),extent_n=size)
    if not optical:
        info.update(min_m=float(data[0][inside&valid].min()/10),max_m=float(data[0][inside&valid].max()/10))
    if (inside&~valid).any():
        raise ValueError(f"Uncovered {name} cells inside province: {info['uncovered_inside']}. Inspect sources.")
    options=dict(driver="GTiff",width=size,height=size,count=len(data),crs=CRS,transform=transform,
                 tiled=True,dtype=data.dtype.name,blockxsize=256,blockysize=256)
    if optical: options.update(compress="JPEG",jpeg_quality=93,photometric="YCBCR",interleave="pixel")
    else: options.update(compress="DEFLATE",predictor=2,nodata=-32768)
    with rio.open(path,"w",**options) as out:
        out.write(data)
        if optical:
            out.update_tags(description="Modified Copernicus Sentinel data 2026. TCI, 9 September UTC. For display only.")
        else:
            out.scales=(.1,)
            out.set_band_unit(1,"m")
            out.update_tags(description="Copernicus GLO-30 DSM. EGM2008. Also used for 80 m model features. See NOTICE.md.")
        out.build_overviews([2,4,8,16,32],Resampling.average)
        out.update_tags(ns="rio_overview",resampling="average")
    info["bytes"]=path.stat().st_size
    (dest/(name+".json")).write_text(json.dumps(info,indent=2),encoding="utf8")
    print(name,{k:v for k,v in info.items() if k!="sources"},flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",type=Path)
    parser.add_argument("display",type=Path)
    parser.add_argument("kind",choices=["surface","rgb","both"],default="both",nargs="?")
    args=parser.parse_args()
    args.stage.mkdir(parents=True,exist_ok=True)
    if args.kind!="rgb": build(args.stage,args.display,False)
    if args.kind!="surface": build(args.stage,args.display,True)
