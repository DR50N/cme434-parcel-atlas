"""Offline layer preparation. Raw files are read from a staging directory, outside the repository.
Run from the repository root with python -m tools.prepare_layers <staging>.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio as rio
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage as ndi
import shapely as sh
from shapely.geometry import Point, LineString, Polygon

from atlas.config import ACCESS, LAYERS, RASTER, CRS

SHAPE = (1100, 1125)
TRANS = from_origin(423360, 4604160, 80, 80)
TRANS40 = from_origin(423360, 4604160, 40, 40)


def save_tif(path, bands, trans, dtype, nodata=None, **tags):
    height, width = next(iter(bands.values())).shape
    with rio.open(path, "w", driver="GTiff", height=height, width=width, count=len(bands),
                  crs=CRS, transform=trans, dtype=dtype, nodata=nodata, tiled=True,
                  compress="DEFLATE", predictor=2) as dst:
        for i, (name, a) in enumerate(bands.items(), 1):
            dst.write(a.astype(dtype), i)
            dst.set_band_description(i, name)
        dst.update_tags(**tags)


def jsonout(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")


def vectors(stage, layers, area):
    source = json.loads((stage / "access.json").read_bytes())
    if source.get("remark"):
        raise ValueError("OSM response includes a query error or warning")
    records = []
    for obj in source["elements"]:
        tags = obj["tags"]
        if obj["type"] == "node":
            geom = Point(obj["lon"], obj["lat"])
        else:
            coords = [(p["lon"], p["lat"]) for p in obj["geometry"]]
            if len(coords) < 2:
                raise ValueError("Incomplete way")
            polygon = coords[0] == coords[-1] and len(coords) > 3 and ("amenity" in tags or "leisure" in tags)
            geom = sh.make_valid(Polygon(coords) if polygon else LineString(coords))
        kind = tags.get("amenity")
        label = ""
        if tags.get("place") in ("city", "town"):
            label = tags.get("name", "")
            kind = "town"
        elif tags.get("waterway") in ("river", "canal"):
            kind = "river"
        elif tags.get("leisure") == "park":
            kind = "park"
        elif tags.get("railway") in ("station", "halt") or tags.get("highway") == "bus_stop" or kind == "bus_station":
            kind = "transit"
        elif tags.get("highway") in ("motorway", "trunk", "primary", "secondary", "tertiary"):
            kind = "road"
        if kind not in ACCESS.values():
            raise ValueError(f"Unexpected OSM feature {kind}")
        records.append(dict(kind=kind, place=label, road_type=tags.get("highway", "") if kind == "road" else "",
                            osm_type=obj["type"], osm_id=obj["id"], geometry=geom))
    g = gpd.GeoDataFrame(records, crs=4326).to_crs(CRS)
    if not g.is_valid.all() or g.is_empty.any():
        raise ValueError("OSM geometry QA failed")
    assert set(g.kind.unique()) == set(ACCESS.values()) - {"centre"}
    assert (g.place == "Karabük").sum() == 1
    g.to_file(layers / "access.gpkg", layer="access", driver="GPKG", index=False)
    towns = g.loc[(g.kind == "town") & g.within(area), ["place", "geometry"]].copy()
    towns.to_crs(4326).to_file(layers/"towns.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
    # Local overview only. Full input geometry stays in access.gpkg for actual measurements.
    outline = area.buffer(100)
    m = g.loc[(g.kind == "river") | ((g.kind == "road") & (g.road_type != "tertiary")), ["kind", "geometry"]]
    m = m.clip(outline, keep_geom_type=True).copy()
    m.geometry = m.simplify(65)
    m.to_crs(4326).to_file(layers/"context.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
    return dict(osm_date=source["osm3s"]["timestamp_osm_base"], osm_features=g.kind.value_counts().to_dict(),
                towns=towns.place.tolist(), access_bbox_swne=[40.68, 31.93, 41.74, 33.52])


def fill(a, good):
    if not good.any():
        raise ValueError("No valid pixels")
    if good.all():
        return a.copy()
    return a[tuple(ndi.distance_transform_edt(~good, return_distances=False, return_indices=True))]


def mean40(a, valid):
    """Circular neighbourhood on the 40 m grid, then mean of four cells on the 80 m grid."""
    axis = np.arange(-3, 4)
    disc = (axis[:, None]**2 + axis**2 <= 9).astype("float32")
    n = ndi.convolve(valid.astype("float32"), disc, mode="constant", cval=0)
    if a is None:
        return n
    av = ndi.convolve(np.where(valid, a, 0).astype("float32"), disc, mode="constant", cval=0)
    res = fill(av/np.maximum(1, n), n > 0)
    return res.reshape(1100, 2, 1125, 2).mean(axis=(1, 3))


def spectral(stage, layers, inside):
    with rio.open(stage / "s2" / "sentinel_20260909.tif") as src:
        assert src.crs.to_epsg() == CRS and src.transform == TRANS40
        assert src.descriptions == ("B02", "B03", "B04", "B08", "B11", "B12", "SCL")
        b, g, r, n, s, t, scl = src.read().astype("float32")
    # These four Element 84 COGs have already been harmonized. Offsets are not applied twice.
    valid = np.isin(scl, [2, 4, 5, 6, 7]) & ((n + s + t) > 0) & ((r+g+b) > 0)
    frac = valid.reshape(1100, 2, 1125, 2).mean(axis=(1, 3))
    if frac[inside].mean() < .95:
        raise ValueError("Insufficient optical coverage")
    rgb = {k: np.rint(255 * np.clip(fill(a, valid)/2500, 0, 1)**.62) for k, a in zip(["Red","Green","Blue"], (r,g,b))}
    save_tif(layers/"sentinel_rgb.tif", rgb, TRANS40, "uint8", date="2026-09-09", source="Copernicus Sentinel-2A L2A via AWS")
    def ratio(a, b):
        return mean40((a-b)/np.maximum(a+b, 1), valid & (a+b > 0))
    features = {"ndvi": ratio(n,r), "ndbi": ratio(s,n), "mndwi": ratio(g,s),
                "nbr": ratio(n,t), "bsi": ratio(s+r,n+b)}
    with rio.open(stage/"cover_2021.tif") as src:
        assert src.crs.to_epsg() == CRS and src.transform == from_origin(423360,4604160,10,10)
        cover = src.read(1)
        if not np.isin(cover, [0,10,20,30,40,50,60,70,80,90,95,100]).all():
            raise ValueError("Invalid WorldCover codes")
        for name, code in [("built_share",50), ("tree_share",10), ("water_share",80)]:
            a = (cover == code).reshape(2200,4,2250,4).mean(axis=(1,3),dtype=np.float32)
            features[name] = mean40(a, np.ones_like(valid))
    return features, float(frac[inside].mean())


def terrain(stage, layers, inside):
    from rasterio.warp import reproject, Resampling
    dem = np.full(SHAPE, np.nan, dtype="float32")
    with rio.open(LAYERS.parent/"display"/"surface.tif") as src:
        assert src.crs.to_epsg()==CRS and src.scales[0]==.1 and src.nodata==-32768
        reproject(src.read(1),dem,src_transform=src.transform,src_crs=src.crs,
                  dst_transform=TRANS,dst_crs=CRS,resampling=Resampling.bilinear,
                  src_nodata=-32768,dst_nodata=np.nan)
        dem *= src.scales[0]
    orig = np.isfinite(dem).astype("uint8")
    if not orig.all(): raise ValueError("Missing GLO-30 pixels. Inspect the source and extent.")
    dy, dx = np.gradient(dem, 80.)
    slope = np.degrees(np.arctan(np.hypot(dx,dy)))
    relief = ndi.maximum_filter(dem, size=5) - ndi.minimum_filter(dem, size=5)
    save_tif(layers/"dem_valid.tif", {"original_coverage":orig}, TRANS, "uint8")
    return {"elevation_m":dem,"slope_deg":slope,"relief_m":relief}, int(((orig==0)&inside).sum())


def build(stage, layers):
    layers.mkdir(parents=True, exist_ok=True)
    source = gpd.read_file(stage/"province.geojson").to_crs(CRS)
    assert len(source)==1 and source.is_valid.all() and str(source.osm_id.iloc[0])=="223455"
    area = source.geometry.iloc[0]
    if not sh.box(*rio.transform.array_bounds(*SHAPE,TRANS)).contains(area.buffer(120)):
        raise ValueError("The grid must cover the province and the optical neighbourhood.")
    gpd.GeoDataFrame({"province":["Karabük"]},geometry=[area],crs=CRS).to_crs(4326).to_file(
        layers/"boundary.geojson", driver="GeoJSON", COORDINATE_PRECISION=10)
    turkey = gpd.read_file(stage/"natural.zip")
    turkey = turkey.loc[turkey.ADM0_A3=="TUR",["geometry"]].copy()
    turkey.geometry = turkey.simplify(.035)
    turkey.to_file(layers/"locator.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
    meta = vectors(stage, layers, area)
    inside = features.geometry_mask([area], SHAPE, TRANS, invert=True)
    bands, valid = spectral(stage, layers, inside)
    topog, holes = terrain(stage, layers, inside)
    bands.update(topog)
    packed = {}
    for name, m in RASTER.items():
        x = bands[name]
        assert x.shape == SHAPE and np.isfinite(x).all() and np.abs(x*m).max() < 32766
        packed[name] = np.rint(x*m)
        print(name, np.percentile(x[inside],[0,50,100]).round(4))
    save_tif(layers/"features.tif", packed, TRANS, "int16", multipliers=json.dumps(RASTER),
             source="Copernicus Sentinel-2A 2026-09-09 AWS, WorldCover 2021, Copernicus GLO-30 DSM")
    meta.update(area_km2=area.area/1e6, optical_valid_fraction=valid, dem_nearest_filled_cells=holes,
                inside_80m_cells=int(inside.sum()),crs=CRS, spectral_date="2026-09-09",
                sentinel_source="Element 84 AWS COG",worldcover_year=2021,stack="cog",
                inputs={name:hashlib.sha256((stage/name).read_bytes()).hexdigest() for name in
                    ["province.geojson","s2/sentinel_20260909.tif",
                     "access.json","cover_2021.tif","natural.zip"]})
    meta["inputs"]["surface.tif"]=hashlib.sha256((LAYERS.parent/"display"/"surface.tif").read_bytes()).hexdigest()
    meta.update(boundary="OSM relation 223455, Geofabrik Türkiye "+(stage/"boundary-date.txt").read_text().strip()+", ODbL 1.0",
                elevation="Copernicus GLO-30 DSM, EGM2008, bilinear to 80 m",origin=[423360,4604160])
    jsonout(layers/"sources.json",meta)
    print(meta)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage",type=Path)
    ap.add_argument("--layers",type=Path,default=LAYERS)
    ns = ap.parse_args()
    build(ns.stage, ns.layers)

    from atlas.geo import Geography
    Geography(ns.layers).save_grid()
