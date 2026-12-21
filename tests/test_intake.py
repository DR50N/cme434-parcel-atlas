"""Only generated records are used, with reserved .invalid addresses for schema tests."""
from pathlib import Path
from io import BytesIO
import csv
import json
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from atlas.config import DEMO, FEATURE_UPLOAD, MANUAL, PUBLIC, SPATIAL
from atlas.intake import (Invalid, number, read_table, clean_listings, manual_table,
                          apply_features)
from atlas.pipeline import save_points, build
from atlas.valuation import compare_site


def example(row,i=0):
    # Deliberately impossible references. These fixtures never satisfy field provenance.
    return dict(row,ilan_no=f"FIXTURE-{i:03d}",url=f"https://test.invalid/fixture/{i}",
                collected_on="2026-12-06",kimden="Belirtilmemiş",location_method="map_pin",accuracy_m="")


@pytest.mark.parametrize("x",[float("inf"),float("nan"),False,"-2","20.1","2,000.00","10/25",None,"=10*2",[],{}])
def test_number_rejects(x):
    with pytest.raises(Invalid):
        number(x,"area",1,20)


def test_numeric_conventions():
    assert number("1,25","floor",0,20)==1.25
    assert np.isnan(number("","floor",0,20,True))
    assert number(0,"floor",0,20)==0


@pytest.mark.parametrize("raw,kind,phrase",[
    (b"\xff","csv","UTF-8"),(b"","csv","Empty"),(b"\x00","csv","unreadable"),
    (b"a,a\n1,2","csv","Duplicate"),(b"a,b\n1","csv","wrong number"),
    (b"a,b,url\n1,2,x","csv","Extra"),(b"a\n1","csv","Missing columns"),
    (b"a,b\n","csv","Expected"),(b"anything","txt",".csv"),
    (b"{}","geojson","FeatureCollection"),(b'{"type":2,"type":4}',"geojson","Repeated"),
    (b'{"features":[],"type":"FeatureCollection","crs":{}}',"geojson","custom CRS"),
    (b'{',"geojson","Malformed"),(b"a,b\n1,2\n3,4","csv","at most")
])
def test_bad_tables(raw,kind,phrase):
    with pytest.raises(Invalid,match=phrase):
        read_table(raw,kind,["a","b"],limit=1)


def test_limits():
    with pytest.raises(Invalid,match="3 MB"):
        read_table(b"x"*3000001,"csv",PUBLIC)
    assert read_table("\ufeffa;b\n1;2,1".encode(),"csv",["a","b"])==[{"a":"1","b":"2,1"}]


@pytest.mark.parametrize("key,value",[
    ("ilan_tarihi","2026-12-07"),("collected_on","2024-02-30"),("ilan_no",None),
    ("ilan_no",""),("ilan_no",True),("ilan_no","=A2"),("url","file:///foo"),("url","https://test.invalid/?x=1"),
    ("url","https://test.invalid/x#y"),("url","https://test.invalid/path space"),("kimden","free text"),
    ("location_method","guessed"),("accuracy_m",-1),("area_m2",0),("fiyat_tl","nan"),("imar_durumu",""),
    ("tapu_durumu","Unknown"),("latitude",91),("longitude",0),("longitude",120),("latitude","33.00")
])
def test_private_rejection(geo,source,key,value):
    row=example(source[0])
    row[key]=value
    with pytest.raises(Invalid,match="Record 1"):
        clean_listings([row],geo,private=True)


def test_duplicates(geo,source):
    a,b=example(source[0]),example(source[1],1)
    for key in ("ilan_no","url"):
        with pytest.raises(Invalid,match="Duplicate"):
            clean_listings([a,dict(b,**{key:a[key]})],geo,private=True)
    with pytest.raises(Invalid,match="1 m"):
        clean_listings([a,example(source[0],1)],geo,private=True)


def test_private_schema_and_course_minimum(geo,source,tmp_path):
    data=[example(row,i) for i,row in enumerate(source[:300])]
    f=tmp_path/"schema_only.csv"
    def write(rows):
        with f.open("w",encoding="utf-8",newline="") as buf:
            w=csv.DictWriter(buf,fieldnames=MANUAL)
            w.writeheader()
            w.writerows(rows)
    write(data[:-1])
    with pytest.raises(Invalid,match="299"):
        manual_table(f,geo)
    write(data)
    result=manual_table(f,geo)
    assert len(result)==300 and set(MANUAL)<=set(result)
    assert result.accuracy_m.isna().all() and result.ilan_no.is_unique
    assert result.unit_tl_m2.iloc[0]==pytest.approx(float(data[0]["fiyat_tl"])/float(data[0]["area_m2"]))
    data[0].update(ilan_tarihi="2026-09-01",collected_on="2026-09-02")
    write(data)
    with pytest.raises(Invalid,match="62-day"):
        manual_table(f,geo)
    with pytest.raises(Invalid,match="undersized"):
        build(geo,result[:2],mode="private")


def test_private_export_dbf_roundtrip(geo,source,tmp_path):
    data=[example(row,i) for i,row in enumerate(source[:2])]
    data[0].update(url="https://test.invalid/"+("düğümlü"*55),emsal="",gabari_m="")
    df=clean_listings(data,geo,private=True)
    df["sample_id"]=["TEST01","TEST02"]
    save_points(df,tmp_path)
    aliases=json.loads((tmp_path/"shapefile_fields.json").read_bytes())
    shp=gpd.read_file(tmp_path/"value_points.shp")
    assert len(aliases["url"])>=2
    assert "".join(shp[aliases["url"]].iloc[0].fillna(""))==data[0]["url"]
    full=gpd.read_file(tmp_path/"value_points.gpkg")
    assert full.url.tolist()==df.url.tolist()
    assert np.isnan(full.emsal.iloc[0])
    regression=pd.read_csv(tmp_path/"regression_dataset.csv")
    assert regression.columns[0]=="ilan_no" and "url" not in regression


def test_formats_equivalent(geo,run):
    for stem,columns in [("add_12_simulated",PUBLIC),("revise_3_simulated",FEATURE_UPLOAD)]:
        results=[]
        for ext in ("geojson","csv"):
            upload=read_table((DEMO/(stem+"."+ext)).read_bytes(),ext,columns)
            result=(apply_features(upload,run.data,geo) if columns==FEATURE_UPLOAD
                    else clean_listings(upload,geo,existing=run.data))
            results.append(result)
        pd.testing.assert_frame_equal(*results)
    assert (results[0].feature_source=="simulation").sum()==3
    assert run.data.feature_source.eq("local").all()
    q=compare_site(geo,run.model,results[0],run.data.iloc[0])
    assert q["position"]["corrected_centre"]
    assert q["location"]["transit_m"]==pytest.approx(results[0].transit_m.iloc[0])


def test_feature_constraints(geo,run):
    r=read_table((DEMO/"revise_3_simulated.csv").read_bytes(),"csv",FEATURE_UPLOAD)[0]
    for patch in [dict(ndvi=2),dict(road_m=-1),dict(tree_share=.8,water_share=.9),
                  dict(longitude=0),dict(longitude=32.623,latitude=41.196),
                  dict(method="unknown"),dict(observed_on="2100-01-01")]:
        with pytest.raises(Invalid,match="Feature record 1"):
            apply_features([dict(r,**patch)],run.data,geo)
    with pytest.raises(Invalid,match="Repeated feature"):
        apply_features([r,r],run.data,geo)


def test_geometry_contract():
    obj=json.loads((DEMO/"add_12_simulated.geojson").read_bytes())
    single=obj["features"][0]
    def validate():
        return read_table(json.dumps(obj).encode("utf8"),"geojson",PUBLIC)
    original=single["geometry"]
    for malformed in [None,{"type":"LineString","coordinates":[32.5,41.]},
                      {"type":"Point","coordinates":[None,41.]},{"type":"Point","coordinates":[32,41,0]}]:
        single["geometry"]=malformed
        with pytest.raises(Invalid,match="Point"):
            validate()
    single["geometry"]=original
    single["properties"]["latitude"]=41.
    with pytest.raises(Invalid,match="duplicate coordinates"):
        validate()
