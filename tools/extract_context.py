"""Select map context for Karabük from Geofabrik's public OSM extract. Offline, display only.
Run as python -m tools.extract_context ../stage/turkey.osm.pbf ../stage.
Do not direct this workflow to the modelling inputs.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import zlib

import pyogrio as pg
import shapely as sh

BOUNDS = (31.82, 40.59, 33.47, 41.80)
LAYERS = {
    "points": (["osm_id","name","place"], "place IS NOT NULL AND name IS NOT NULL"),
    "lines": (["osm_id","name","highway","waterway","railway","other_tags"],
              "highway IS NOT NULL OR railway IS NOT NULL OR waterway IS NOT NULL"),
    "multipolygons": (["osm_id","osm_way_id","name","landuse","leisure","building","natural","amenity","other_tags"],
                      'landuse IS NOT NULL OR leisure IS NOT NULL OR building IS NOT NULL OR "natural" IS NOT NULL OR amenity IS NOT NULL')
}


def replication_date(path):
    """Read the optional osmosis_replication_timestamp from the actual OSM PBF header."""
    def varint(obj,p):
        n=0
        for i in range(10):
            b=obj[p]; p+=1
            n|=(b&127) << (7*i)
            if b<128: return n,p
        raise ValueError("Invalid OSM header.")
    def fields(obj):
        p=0; out={}
        while p<len(obj):
            tag,p=varint(obj,p)
            if tag%8==0:
                v,p=varint(obj,p)
            elif tag%8==2:
                size,p=varint(obj,p)
                v=obj[p:p+size]
                p+=size
            else:
                raise ValueError("Unexpected OSM header encoding.")
            out[tag>>3]=v
        return out
    with path.open("rb") as f:
        size=int.from_bytes(f.read(4),'big')
        if size>65536: raise ValueError("Oversized header.")
        descriptor=fields(f.read(size))
        if descriptor[1]!=b'OSMHeader' or descriptor[3]>1048576: raise ValueError("Invalid OSM header.")
        blob=fields(f.read(descriptor[3]))
        attrs=fields(blob[1] if 1 in blob else zlib.decompress(blob[3]))
        return datetime.fromtimestamp(attrs[32],timezone.utc).isoformat() if 32 in attrs else None


def extract(path,stage):
    stage.mkdir(parents=True,exist_ok=True)
    with path.open("rb") as src:
        digest=hashlib.file_digest(src,"sha256").hexdigest()
    metadata=dict(sha256=digest,replication_utc=replication_date(path),extent_wsen=list(BOUNDS))
    print(metadata,flush=True)
    record=stage/"extract.json"
    if record.exists() and json.loads(record.read_text())!=metadata:
        raise ValueError("Use a fresh folder for a new extract.")
    record.write_text(json.dumps(metadata,indent=2))
    for layer,(columns,where) in LAYERS.items():
        target=stage/(layer+".gpkg")
        if target.exists():
            print("Using staged",target,flush=True)
            continue
        print("Reading",layer,flush=True)
        g=pg.read_dataframe(path,layer=layer,bbox=BOUNDS,where=where,columns=columns)
        if g.empty: raise ValueError("No local features for "+layer)
        # Filter tags before persisting. No address, contact or free-text property is needed.
        if "other_tags" in g:
            for k in (["ref","tunnel","bridge"] if layer=="lines" else ["water","waterway"]):
                g[k]=g.other_tags.str.extract('"'+k+'"\\s*=>\\s*"([^"]+)"',expand=False)
            g=g.drop(columns="other_tags")
        if layer=="multipolygons":
            g.loc[g.building.notna(),"name"]=None
        g=g[g.geometry.notna()&(~g.geometry.is_empty)].copy()
        g.geometry=sh.make_valid(g.geometry.to_numpy())
        g.to_file(target,driver="GPKG",layer=layer,index=False)
        print(layer,len(g),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("stage",type=Path)
    args=parser.parse_args()
    extract(args.file,args.stage)
