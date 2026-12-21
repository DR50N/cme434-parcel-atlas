"""Optional one-off Overpass query for public geographic features only.
The included snapshot is preferred for replication. A later query changes the source date.
"""
from pathlib import Path
import argparse
import json
from urllib.parse import urlencode
from urllib.request import Request,urlopen

BBOX="(40.68,31.93,41.74,33.52)"
CATEGORIES=[
    ("way","highway","motorway|trunk|primary|secondary|tertiary"),
    ("way","waterway","river|canal"),
    ("nw","leisure","park"),
    ("nw","amenity","school|hospital|university|bus_station"),
    ("node","highway","bus_stop"),
    ("node","railway","station|halt"),
    ("node","place","city|town"),
]


def acquire(stage):
    stage.mkdir(parents=True,exist_ok=True)
    file=stage/"access.json"
    if file.exists():
        raise FileExistsError("Use a fresh staging directory to preserve previous data.")
    body="".join(f'{kind}[{tag}~"^({types})$"]{BBOX};' for kind,tag,types in CATEGORIES)
    query="[out:json][timeout:115];("+body+");out geom;"
    url="https://overpass-api.de/api/interpreter?"+urlencode({"data":query})
    req=Request(url,headers={"User-Agent":"ParcelAtlas-CME434/1.0 (Karabuk academic study)"})
    with urlopen(req,timeout=150) as r:
        raw=r.read()
    response=json.loads(raw)
    if response.get("remark") or not response.get("elements"):
        raise ValueError("Incomplete Overpass results")
    file.write_bytes(raw)
    print(len(response["elements"]),response["osm3s"]["timestamp_osm_base"])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("stage",type=Path)
    acquire(p.parse_args().stage)
