"""Check the independent, display-only vector snapshots and their viewport service."""
import hashlib
import json
import math

import geopandas as gpd
import numpy as np
import pyogrio
import pytest
import shapely as sh

from atlas.config import LAYERS
from atlas.intake import Invalid
from atlas.vector_display import MIN_ZOOM, VectorDisplay


FOLDER = LAYERS.parent / "display"


@pytest.fixture(scope="module")
def vectors():
    return VectorDisplay(FOLDER)


def viewport(z, centre=(32.62312, 41.19554), size=(1240,780)):
    x, y = centre
    sx = 360/(256*2**z)
    sy = sx*math.cos(math.radians(y))
    return x-sx*size[0]/2, y-sy*size[1]/2, x+sx*size[0]/2, y+sy*size[1]/2


def test_display_artifacts():
    info = json.loads((FOLDER/"vector_info.json").read_text(encoding="utf8"))
    for source, filename in [("osm", "context.gpkg"), ("microsoft", "footprints.gpkg")]:
        record = info[source]["output"]
        path = FOLDER/filename
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"]
        table = pyogrio.read_info(path)
        assert table["features"] == record["rows"] > 0
        assert table["crs"] == "EPSG:4326"
        assert record["invalid_after_reopen"] == 0
    assert "building" not in info["osm"]["by_kind"]
    assert not pyogrio.read_info(FOLDER/"footprints.gpkg")["fields"].size
    assert "Community Data License Agreement" in (FOLDER/"CDLA-Permissive-2.0.txt").read_text(encoding="utf8")


@pytest.mark.parametrize("z", [10.5, 11, 12, 13, 14, 15, 16, 17, 18, 19])
def test_visible_geometry(vectors, z):
    bounds = viewport(z)
    result = vectors.read(*bounds, z)
    assert result["type"] == "FeatureCollection"
    features = result["features"]
    assert features
    json.dumps(result, allow_nan=False)
    observed = set()
    for f in features:
        p = f["properties"]
        assert f["type"] == "Feature" and MIN_ZOOM[p["kind"]] <= z
        assert p.keys() <= {"kind", "name", "ref", "tunnel", "bridge"}
        assert f["geometry"]["type"] in {"Polygon", "LineString", "Point"}
        assert p["kind"] != "building" or p == {"kind": "building"}
        observed.add(p["kind"])
    assert ("building" in observed) == (z >= 15)
    assert ("street" in observed) == (z >= 13)
    assert {"major", "river"} <= observed
    shapes = sh.from_geojson([json.dumps(f["geometry"]) for f in features])
    assert np.all(sh.is_valid(shapes)) and not np.any(sh.is_empty(shapes))
    # Display labels and vertices are rounded to 5–7 decimal places depending on scale.
    assert sh.box(*bounds).buffer(.000008).covers(sh.box(*sh.total_bounds(shapes)))


def test_real_footprints_all_six_towns(vectors):
    towns = gpd.read_file(LAYERS/"towns.geojson")
    assert len(towns) == 6
    for town in towns.geometry:
        bounds = viewport(17, (town.x, town.y), (700, 520))
        sample = vectors.read(*bounds, 17)["features"]
        roofs = sh.from_geojson([json.dumps(f["geometry"]) for f in sample
                                 if f["properties"]["kind"] == "building"])
        assert len(roofs) > 0
        raw = pyogrio.read_dataframe(FOLDER/"footprints.gpkg", bbox=bounds).geometry.to_numpy()
        # An interior stored estimate must match its displayed geometry up to display rounding.
        chosen = raw[sh.within(raw, sh.box(*bounds))]
        assert len(chosen) and sh.equals_exact(chosen[0], roofs, tolerance=1e-7, normalize=True).any()


@pytest.mark.parametrize("args", [
    (32, 41, 32, 42, 11), (32, 42, 33, 41, 11), (32, 41, 33, 42, 19),
    (32, 41, 33, 42, 10.4), (32, 41, 33, 42, 19.1), (32, 41, 33, 42, float("nan")),
    (32, 41, 33, float("inf"), 11), (32, 41, None, 42, 11)
])
def test_invalid_viewport(vectors, args):
    with pytest.raises(Invalid):
        vectors.read(*args)


def test_outside_and_missing_data(vectors, tmp_path):
    assert vectors.read(31, 40, 31.01, 40.01, 13)["features"] == []
    absent = VectorDisplay(tmp_path)
    assert not absent.available
    with pytest.raises(Invalid, match="unavailable"):
        absent.read(*viewport(14), 14)
