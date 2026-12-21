"""Build display-only geographic context. No listing, model or distance input is read.

Run tools.extract_context and tools.fetch_footprints into one staging directory,
and place the CDLA-Permissive-2.0.txt licence text there before running this tool.
Only geometry and a small set of cartographic labels survive into the display data.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
from itertools import islice
import json
from pathlib import Path
import re
from shutil import copyfile

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely as sh

from atlas.config import CRS, LAYERS


def load_osm(stage, meta):
    lines = gpd.read_file(stage / "lines.gpkg")
    areas = gpd.read_file(stage / "multipolygons.gpkg")
    places = gpd.read_file(stage / "points.gpkg")
    if not all(d.crs.to_epsg() == 4326 for d in (lines, areas, places)):
        raise ValueError("Expected an EPSG:4326 extract.")
    meta["staged_rows"] = dict(lines=len(lines), multipolygons=len(areas), points=len(places))
    meta["staged_mixed_areas"] = int((areas.geom_type == "GeometryCollection").sum())
    # Anchor public-service symbols to a point on the mapped facility, never to a guessed address.
    # Do this before clipping or splitting polygons to avoid duplicate labels.
    poi = areas.loc[areas.amenity.isin(["school", "hospital", "bus_station", "university",
                    "college", "marketplace", "fire_station", "theatre"]) & areas.name.notna()].copy()
    poi["kind"] = "poi"
    poi.geometry = poi.geometry.representative_point()
    places["kind"] = places.place.where(places.place.isin(["village", "suburb", "neighbourhood", "hamlet"]))
    places = pd.concat([places.dropna(subset="kind"), poi], ignore_index=True)
    areas = areas[areas.building.isna()].copy()
    areas["kind"] = areas.landuse.map({"forest": "forest", "residential": "residential",
                                       "industrial": "industrial", "grass": "grass",
                                       "meadow": "grass", "reservoir": "water"})
    areas.loc[areas.leisure == "park", "kind"] = "park"
    areas.loc[areas.natural == "wood", "kind"] = "forest"
    areas.loc[areas.natural == "grassland", "kind"] = "grass"
    areas.loc[areas.natural == "water", "kind"] = "water"
    areas = areas.dropna(subset="kind")
    roads = {
        "major": ["motorway", "trunk"], "primary": ["primary"], "secondary": ["secondary"],
        "tertiary": ["tertiary"], "street": ["residential", "unclassified", "living_street", "road"],
        "service": ["service", "busway"], "track": ["track"],
        "path": ["path", "footway", "cycleway", "bridleway", "pedestrian", "steps"]
    }
    lines["kind"] = lines.highway.str.replace(r"_link$", "", regex=True).map(
        {value: k for k, values in roads.items() for value in values})
    lines.loc[lines.railway.isin(["rail", "narrow_gauge"]), "kind"] = "rail"
    lines.loc[lines.waterway.isin(["river", "canal"]), "kind"] = "river"
    lines.loc[lines.waterway == "stream", "kind"] = "stream"
    lines = lines.dropna(subset="kind").copy()
    # Only positive bridge and tunnel tags are passed to the renderer.
    lines["bridge"] = lines.bridge.isin(["yes", "movable", "viaduct", "low_water_crossing", "boardwalk"])
    lines["tunnel"] = lines.tunnel.isin(["yes", "culvert"])
    extent = sh.box(*meta["extent_wsen"])
    components = []
    for frame, shape_type in [(places, "Point"), (lines, "LineString"), (areas, "Polygon")]:
        frame = frame[[c for c in ("kind", "name", "ref", "bridge", "tunnel", "geometry") if c in frame]].copy()
        # The extract has already gone through make_valid. Keep only correctly dimensioned parts.
        frame = frame.explode(ignore_index=True).explode(ignore_index=True)
        frame = frame[(frame.geom_type == shape_type) & frame.is_valid & ~frame.is_empty].copy()
        outside = ~frame.geometry.within(extent)
        if outside.any():
            frame.loc[outside, "geometry"] = frame.loc[outside, "geometry"].intersection(extent)
            frame = frame.explode(ignore_index=True)
        frame = frame[(frame.geom_type == shape_type) & frame.is_valid & ~frame.is_empty].copy()
        components.append(frame)
    out = pd.concat(components, ignore_index=True)
    for field in ("bridge", "tunnel"):
        out[field] = out[field].eq(True)
    for field in ("name", "ref"):
        # No raw tags, addresses, free text or URLs. All labels remain plain text.
        def label(x):
            if not isinstance(x, str):
                return None
            s = " ".join(x.split())
            if len(s) > 90 or re.search(r"[<>@]|://|\d{8}", s):
                return None
            return s or None
        out[field] = out[field].map(label)
    return out


def footprints(stage, meta, focus):
    keep = []
    sh.prepare(focus)
    all_rows = invalid = 0
    for src in meta["tiles"]:
        path = stage / ("ms-" + src["quadkey"] + ".gz")
        if hashlib.sha256(path.read_bytes()).hexdigest() != src["sha256"]:
            raise ValueError("Footprint input changed. Check the tile manifest.")
        with gzip.open(path, "rb") as f:
            while rows := list(islice(f, 20000)):
                shapes = sh.from_geojson(rows)
                all_rows += len(shapes)
                valid = sh.is_valid(shapes) & ~sh.is_empty(shapes) & (sh.get_type_id(shapes) == 3)
                invalid += int((~valid).sum())
                shapes = shapes[valid]
                keep.append(shapes[sh.intersects(focus, shapes)])
    parts = np.concatenate(keep)
    # Suppress exact duplicates spanning tile seams. No filtering or merging against OSM buildings.
    _, ids = np.unique(sh.to_wkb(sh.normalize(parts)), return_index=True)
    meta.update(source_rows=all_rows, invalid_or_not_polygon=invalid,
                intersecting=len(parts), exact_duplicate_count=len(parts)-len(ids))
    return gpd.GeoDataFrame(geometry=parts[np.sort(ids)], crs=4326)


def record(frame, path, layer):
    if not len(frame) or not frame.is_valid.all() or frame.is_empty.any():
        raise ValueError(f"Empty or invalid {layer} data.")
    pyogrio.write_dataframe(frame, path, layer=layer, driver="GPKG", spatial_index=True)
    check = pyogrio.read_dataframe(path, layer=layer)
    if len(check) != len(frame) or not check.is_valid.all() or check.crs != frame.crs:
        raise ValueError(f"Round trip failed for {layer}.")
    if not sh.equals_exact(check.geometry.to_numpy(), frame.geometry.to_numpy(), tolerance=1e-9).all():
        raise ValueError(f"Coordinates changed for {layer}.")
    return dict(rows=len(frame), bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(), crs=frame.crs.to_string(),
                extent_wsen=frame.total_bounds.tolist(), invalid_after_reopen=int((~check.is_valid).sum()))


def build(stage, dest):
    dest.mkdir(parents=True, exist_ok=True)
    names = ["context.gpkg", "footprints.gpkg", "vector_info.json", "CDLA-Permissive-2.0.txt"]
    if dest.resolve() == LAYERS.resolve() or any((dest/name).exists() for name in names):
        raise FileExistsError("Choose a fresh vector display destination.")
    license_file = stage / names[3]
    if "Community Data License Agreement" not in license_file.read_text(encoding="utf-8"):
        raise ValueError("Add the complete CDLA-Permissive-2.0.txt notice to the staging folder.")
    boundary = gpd.read_file(LAYERS / "boundary.geojson").to_crs(4326).geometry.iloc[0]
    towns = gpd.read_file(LAYERS / "towns.geojson").to_crs(CRS)
    osm = json.loads((stage / "extract.json").read_text(encoding="utf-8"))
    osm.update(source="https://download.geofabrik.de/europe/turkey.html",
               attribution="© OpenStreetMap contributors · ODbL 1.0", license="https://www.openstreetmap.org/copyright")
    ms = dict(source="https://github.com/microsoft/GlobalMLBuildingFootprints",
              attribution="Microsoft Global ML Building Footprints", license="https://cdla.dev/permissive-2-0/",
              tiles=json.loads((stage / "footprints.json").read_text(encoding="utf-8")),
              selection="Complete polygons intersecting the OSM province plus a 0.02 degree display margin.",
              limitations="Automated image interpretation. Roof outlines may be offset, missing or stale. No legal boundaries, survey accuracy, heights or building identities.")
    context = load_osm(stage, osm)
    osm["by_kind"] = context.kind.value_counts().to_dict()
    osm["intersecting_province"] = context.loc[context.intersects(boundary), "kind"].value_counts().to_dict()
    print("Context", osm["by_kind"], flush=True)
    roofs = footprints(stage, ms, boundary.buffer(.02))
    centres = roofs.to_crs(CRS).centroid
    ms["centres_inside_province"] = int(centres.within(gpd.GeoSeries([boundary], crs=4326).to_crs(CRS).iloc[0]).sum())
    ms["centres_within_1km_of_town_label"] = {
        town.place: int((centres.distance(town.geometry) <= 1000).sum()) for town in towns.itertuples()}
    print("Footprints", ms["centres_inside_province"], ms["centres_within_1km_of_town_label"], flush=True)
    osm["output"] = record(context, dest / names[0], "context")
    ms["output"] = record(roofs, dest / names[1], "footprints")
    copyfile(license_file, dest / names[3])
    (dest / names[2]).write_text(json.dumps(dict(osm=osm, microsoft=ms), indent=2, ensure_ascii=False),
                                encoding="utf-8")


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("stage", type=Path)
    arg.add_argument("display", type=Path)
    args = arg.parse_args()
    build(args.stage, args.display)
