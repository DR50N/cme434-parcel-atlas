"""Fetch only the Karabük quadkeys of Microsoft's public ML footprints for optional display."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import math
from pathlib import Path
from urllib.request import urlopen

import geopandas as gpd
from shapely.geometry import box
from atlas.config import LAYERS

BASE="https://minedbuildings.z5.web.core.windows.net/global-buildings/"


def quad_bounds(code):
    x=y=0
    for digit in code:
        x=2*x+(int(digit)&1)
        y=2*y+int(digit)//2
    n=2**len(code)
    def lat(k): return math.degrees(math.atan(math.sinh(math.pi*(1-2*k/n))))
    return box(360*x/n-180,lat(y+1),360*(x+1)/n-180,lat(y))


def fetch(stage):
    stage.mkdir(exist_ok=True,parents=True)
    manifest=stage/"ms.csv"
    if not manifest.exists():
        with urlopen(BASE+"dataset-links.csv",timeout=55) as r:
            manifest.write_bytes(r.read())
    region=gpd.read_file(LAYERS/"boundary.geojson").geometry.iloc[0].buffer(.02)
    with manifest.open(encoding="utf-8-sig",newline="") as f:
        rows=[r for r in csv.DictReader(f) if r["Location"]=="Turkey" and quad_bounds(r["QuadKey"]).intersects(region)]
    if not rows or len(rows)>12: raise ValueError("Check the current data catalogue.")
    def task(r):
        url,code=r["Url"],r["QuadKey"]
        if not url.startswith(BASE) or "RegionName=Turkey/" not in url: raise ValueError("Unrecognised dataset URL.")
        dest=stage/("ms-"+code+".gz")
        if not dest.exists():
            with urlopen(url,timeout=100) as response:
                content=response.read()
            if not gzip.decompress(content).startswith(b'{'): raise ValueError("Unexpected encoding")
            dest.write_bytes(content)
        record=dict(quadkey=code,url=url,catalogue_upload=r["UploadDate"],sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
        print(code,dest.stat().st_size,flush=True)
        return record
    with ThreadPoolExecutor(2) as pool:
        out=list(pool.map(task,rows))
    (stage/"footprints.json").write_text(json.dumps(out,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",type=Path)
    fetch(parser.parse_args().stage)
