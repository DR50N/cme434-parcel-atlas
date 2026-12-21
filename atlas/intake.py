"""Strict tabular intake. No web requests and no free-text forwarding to the browser."""
from __future__ import annotations
import csv
from datetime import date
import io
import json
import re
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from .config import (DEEDS, FEATURE_UPLOAD, LABEL, MANUAL, PUBLIC, RASTER, SELLERS, SPATIAL, ZONES)


class Invalid(ValueError):
    """Safe, user-facing validation message."""


def number(value, field, lo, hi, optional=False):
    if optional and (value is None or str(value).strip().casefold() in ("", "na", "nan", "belirtilmemiş")):
        return np.nan
    try:
        if isinstance(value, bool):
            raise ValueError
        n = float(str(value).strip().replace(",","."))
        if not np.isfinite(n) or not lo <= n <= hi:
            raise ValueError
    except (TypeError,ValueError,OverflowError) as exc:
        raise Invalid(f"{field} must be a number from {lo:g} to {hi:g}. Use no thousands separators.") from exc
    return n


def one_of(value, field, choices):
    if not isinstance(value,str) or value.strip() not in choices:
        raise Invalid(f"{field} must be one of " + ", ".join(choices) + ".")
    return value.strip()


def iso(value, field):
    try:
        d = date.fromisoformat(str(value))
        if d.isoformat() != value or d > date.today() or d.year < 2000:
            raise ValueError
    except (ValueError, TypeError):
        raise Invalid(f"{field} needs YYYY-MM-DD, from 2000 through today.") from None
    return d.isoformat()


def profile(row, optional=False):
    return dict(area_m2=number(row.get("area_m2"),"Parcel area (m²)",1,10000000),
                imar_durumu=one_of(row.get("imar_durumu"),"Zoning",ZONES),
                emsal=number(row.get("emsal"),"Emsal",0,20,optional),
                gabari_m=number(row.get("gabari_m"),"Height limit (m)",0,1000,optional),
                tapu_durumu=one_of(row.get("tapu_durumu"),"Title deed",DEEDS))


def coordinates(row):
    return (number(row.get("longitude"),"Longitude",-180,180),number(row.get("latitude"),"Latitude",-90,90))


def _pairs(seq):
    obj = {}
    for k,v in seq:
        if k in obj:
            raise Invalid("Repeated JSON field. Use the template once per field.")
        obj[k] = v
    return obj


def read_table(raw, kind, columns, limit=500):
    if len(raw)>3_000_000:
        raise Invalid("Maximum input is 3 MB.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Invalid("Save the file as UTF-8.") from None
    if not text.strip() or "\x00" in text:
        raise Invalid("Empty or unreadable file.")
    try:
        if kind == "csv":
            sep = ";" if text.splitlines()[0].count(";")>text.splitlines()[0].count(",") else ","
            reader = csv.reader(io.StringIO(text),delimiter=sep,strict=True)
            header = [k.strip() for k in next(reader)]
            check_fields(header,columns)
            rows = []
            for idx,values in enumerate(reader,2):
                if not values:
                    continue
                if len(values)!=len(header):
                    raise Invalid(f"Line {idx} has the wrong number of cells.")
                rows.append(dict(zip(header,values)))
                if len(rows)>limit:
                    raise Invalid(f"Use at most {limit} records per file.")
        elif kind == "geojson":
            js = json.loads(text, object_pairs_hook=_pairs)
            if not isinstance(js,dict) or js.get("type")!="FeatureCollection" or not isinstance(js.get("features"),list):
                raise Invalid("A GeoJSON FeatureCollection of Point features is required.")
            if set(js)-{"type","features","name","bbox"}:
                raise Invalid("Use standard WGS84 GeoJSON with no custom CRS.")
            rows = []
            for i,feat in enumerate(js["features"],1):
                if not isinstance(feat,dict) or feat.get("type")!="Feature" or not isinstance(feat.get("properties"),dict):
                    raise Invalid(f"Feature {i} is missing its properties.")
                geom = feat.get("geometry")
                coords = geom.get("coordinates") if isinstance(geom,dict) else None
                if (not isinstance(coords,list) or len(coords)!=2 or geom.get("type")!="Point" or
                    any(type(x) not in (float,int) for x in coords)):
                    raise Invalid(f"Feature {i} must be a Point [longitude, latitude].")
                if len(rows)>=limit:
                    raise Invalid(f"Use at most {limit} records per file.")
                row = feat["properties"].copy()
                if "longitude" in row or "latitude" in row:
                    raise Invalid(f"Feature {i} has duplicate coordinates. Use geometry only.")
                row.update(longitude=coords[0],latitude=coords[1])
                check_fields(list(row),columns)
                rows.append(row)
        else:
            raise Invalid("Choose a .csv or .geojson file.")
    except Invalid:
        raise
    except (ValueError, csv.Error, RecursionError,StopIteration):
        raise Invalid("Malformed file. Start from a fresh template.") from None
    if not 1<=len(rows)<=limit:
        raise Invalid(f"Expected 1 to {limit} rows.")
    return rows


def check_fields(header, columns):
    if len(header)!=len(set(header)):
        raise Invalid("Duplicate column names.")
    missing = set(columns)-set(header)
    if missing:
        raise Invalid("Missing columns — " + ", ".join(sorted(missing)) + ".")
    if set(header)-set(columns):
        raise Invalid("Extra columns are prohibited. Remove identifiers, URLs, names, contacts and unlisted fields.")


def clean_listings(rows, geo, private=False, existing=None):
    clean = []
    for i, r in enumerate(rows,1):
        try:
            lon, lat = coordinates(r)
            price = number(r["fiyat_tl"], "Asking price (TL)",1,1e12)
            row = dict(ilan_tarihi=iso(r["ilan_tarihi"],"İlan tarihi"),longitude=lon,latitude=lat,
                       fiyat_tl=price,**profile(r,optional=True))
            if private:
                if type(r["ilan_no"]) not in (str, int):
                    raise Invalid("Supply İlan No as a code without blanks.")
                aid = str(r["ilan_no"]).strip()
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,39}",aid):
                    raise Invalid("Check İlan No. Use the listing code only.")
                url = str(r["url"]).strip()
                try:
                    parts = urlsplit(url)
                    good = (parts.scheme in ("https","http") and parts.hostname and "." in parts.hostname
                            and not parts.username and not parts.password and not parts.query and not parts.fragment)
                except ValueError:
                    good=False
                if not good or len(url)>2000 or re.search(r"[\x00-\x20]",url):
                    raise Invalid("Supply a canonical public listing URL without login data, query or fragments.")
                row.update(ilan_no=aid, url=url, collected_on=iso(r["collected_on"],"Collection date"),
                    kimden=one_of(r["kimden"],"Seller class",SELLERS),
                    location_method=one_of(r["location_method"],"Location method",["map_pin","parcel_centroid","gnss"]),
                    accuracy_m=number(r["accuracy_m"],"Position uncertainty (m)",0,10000,True))
                if row["ilan_tarihi"]>row["collected_on"]:
                    raise Invalid("The ad date is after the collection date.")
            row[LABEL] = price/row["area_m2"]
            clean.append(row)
        except Invalid as e:
            raise Invalid(f"Record {i} — {e}") from None
    df=pd.DataFrame(clean)
    if private and (df.ilan_no.duplicated().any() or df.url.duplicated().any()):
        raise Invalid("Duplicate URL or İlan No. Resolve the possible repeat listing.")
    df["x"],df["y"] = geo.project(df.longitude,df.latitude)
    inside = np.zeros(len(df),dtype=bool)
    finite = np.isfinite(df.x.to_numpy()) & np.isfinite(df.y.to_numpy())
    if finite.any():
        inside[finite] = geo.contains(df.x.to_numpy()[finite],df.y.to_numpy()[finite])
    if not inside.all():
        i=np.where(~inside)[0][0]+1
        raise Invalid(f"Record {i} lies outside Karabük Province. Check WGS84 coordinate order.")
    coords=df[["x","y"]].to_numpy()
    if cKDTree(coords).query_pairs(1.0):
        raise Invalid("Two locations are within 1 m. Check for duplicate ads or imprecise pins.")
    if existing is not None and np.min(cKDTree(existing[["x","y"]]).query(coords)[0])<=1.0:
        raise Invalid("A location is already in this version (within 1 m). Do not re-add the same parcel.")
    df = pd.concat([df,geo.spatial(df.x,df.y)],axis=1)
    df["feature_source"]="local"
    df["feature_date"]=geo.sources["spectral_date"]
    return df


def manual_table(path,geo,minimum=300):
    """Private-only import. A program cannot establish that a person collected each ad."""
    rows=read_table(path.read_bytes(),path.suffix[1:].lower(),MANUAL,limit=10000)
    df=clean_listings(rows,geo,private=True)
    if len(df)<minimum:
        raise Invalid(f"Found {len(df)} unique records. At least {minimum} are required for the course.")
    window=(pd.to_datetime(df.collected_on).max()-pd.to_datetime(df.collected_on).min()).days
    if window>62:
        raise Invalid(f"The collection interval spans {window} days. This project uses a 62-day limit.")
    return df


def apply_features(rows, df, geo):
    """A point survey supersedes local samples only at its matched listing. Keep provenance."""
    df=df.copy()
    tree=cKDTree(df[["x","y"]].to_numpy())
    seen=set()
    for i,r in enumerate(rows,1):
        try:
            lon,lat=coordinates(r)
            x,y=geo.project(lon,lat)
            if not (np.isfinite(x) and np.isfinite(y) and bool(geo.contains(x,y))):
                raise Invalid("Point is outside the study boundary.")
            dist,j=tree.query((float(x),float(y)))
            if dist>.5:
                raise Invalid("No matching listing within 0.5 m. Upload its label first.")
            if int(j) in seen:
                raise Invalid("Repeated feature location.")
            seen.add(int(j))
            vals={}
            for field in SPATIAL:
                if field.endswith("_share"):
                    lim=(0,1)
                elif field in ("ndvi","ndbi","mndwi","nbr","bsi"):
                    lim=(-1,1)
                elif field=="elevation_m":
                    lim=(-100,4000)
                elif field=="slope_deg":
                    lim=(0,90)
                elif field=="relief_m":
                    lim=(0,4000)
                else:
                    lim=(0,200000)
                vals[field]=number(r[field],field,*lim)
            if sum(vals[k] for k in ("water_share","tree_share","built_share"))>1.001:
                raise Invalid("Land-cover shares cannot sum above 1.")
            df.loc[j,SPATIAL]=[vals[k] for k in SPATIAL]
            df.loc[j,"feature_source"]=one_of(r["method"],"Feature method",["field","gee","gis","simulation"])
            df.loc[j,"feature_date"]=iso(r["observed_on"],"Observation date")
        except Invalid as exc:
            raise Invalid(f"Feature record {i} — {exc}") from None
    return df
