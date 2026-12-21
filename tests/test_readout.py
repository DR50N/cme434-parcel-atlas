"""Cross-check the atlas readouts with the preserved, projected model artefacts."""
import io

import numpy as np
import pytest
from rasterio.io import MemoryFile
from shapely.geometry import shape, Point

from atlas.cartography import CUTS
from atlas.geo import TO_LL
from atlas.map_readout import distribution


HEAD = {"X-Atlas-Request": "local"}


def test_region_context(client):
    data = client.get("/api/cartography").get_json()
    assert set(data) == {"locator", "surroundings", "contextLines"}
    assert any(shape(f["geometry"]).covers(Point(32.623115, 41.19554)) for f in data["locator"]["features"])
    assert {f["properties"]["kind"] for f in data["contextLines"]["features"]} == {"road", "river"}
    assert len(data["surroundings"]["features"]) == 18
    for key, prop in [("surroundings", "place"), ("contextLines", "kind")]:
        assert all(set(f["properties"]) == {prop} for f in data[key]["features"])


def test_legend_breaks():
    x = np.array([74, 75, 90, 100, 115, 140, 190, 191], dtype="float32")
    assert distribution({"index": x}) == [1, 1, 1, 1, 1, 1, 2]


@pytest.mark.parametrize("zone", ["Konut", "Ticaret", "Sanayi"])
def test_legend_and_probe_match_export(client, zone):
    stats = client.get(f"/api/grid?zone={zone}").get_json()
    assert sum(stats["counts"]) == stats["size"] == 157631
    assert stats["profile"]["imar_durumu"] == zone
    if zone == "Konut":
        assert stats["counts"] == [13786,29474,35554,38222,28345,11263,987]
        assert stats["limited_n"] == 103695
    with MemoryFile(client.get(f"/api/export/grid?zone={zone}").data) as mem, mem.open() as src:
        prices, index, caution = src.read()
        valid = prices != src.nodata
        assert np.count_nonzero(valid) == stats["size"]
        assert int(caution[valid].sum()) == stats["limited_n"]
        assert np.histogram(index[valid], [-np.inf, *CUTS, np.inf])[0].tolist() == stats["counts"]
        assert float(np.median(prices[valid])) == pytest.approx(stats["median"], rel=1e-6)
        for kind in np.unique(caution[valid]):
            rows, cols = np.nonzero(valid & (caution == kind))
            for i in np.unique(np.linspace(0, len(rows) - 1, 9, dtype=int)):
                r, c = rows[i], cols[i]
                x, y = src.xy(r, c)
                lon, lat = TO_LL.transform(x, y)
                res = client.post(f"/api/probe?zone={zone}", headers=HEAD, json={"longitude":lon, "latitude":lat})
                assert res.status_code == 200
                probe = res.get_json()
                assert probe["status"] == "cell" and probe["version"] == "S01"
                assert (probe["row"],probe["column"]) == (r, c)
                assert probe["centre"] == pytest.approx([lat,lon], abs=1e-8)
                assert probe["unit"] == pytest.approx(prices[r,c], rel=1e-6)
                assert probe["index"] == pytest.approx(index[r,c], rel=1e-6)
                assert probe["limited"] == bool(kind) == bool(probe["reasons"])
                assert probe["nearest_m"] >= 0 and 0 <= probe["slope_deg"] <= 90
                assert -1 <= probe["ndvi"] <= 1
                assert ("over 5 km from a sample" in probe["reasons"]) == (probe["nearest_m"]>5000)


def test_probe_edge_has_no_fabricated_price(client, geo):
    # Find a genuine sliver inside the vector polygon whose pixel centre falls outside.
    for x, y in [xy for piece in getattr(geo.area, "geoms", (geo.area,)) for xy in list(piece.exterior.coords)[::3]]:
        for dx,dy in [(1,1),(1,-1),(-1,1),(-1,-1)]:
            xx, yy = x+dx, y+dy
            if not geo.contains(xx,yy):
                continue
            col, row = (~geo.transform) @ (xx,yy)
            if geo.mask[int(row),int(col)]:
                continue
            lon,lat = TO_LL.transform(xx, yy)
            d = client.post("/api/probe",headers=HEAD,json={"longitude":lon,"latitude":lat}).get_json()
            assert d["status"]=="edge" and "unit" not in d and "index" not in d
            return
    pytest.fail("No edge sample was located")


def test_probe_requires_same_origin_and_validates(client):
    obj = {"latitude":39,"longitude":31}
    assert client.post("/api/probe",json=obj).status_code==403
    assert client.post("/api/probe",headers=dict(HEAD,Origin="https://example.invalid"),json=obj).status_code==403
    d = client.post("/api/probe",headers=HEAD,json=obj).get_json()
    assert d["status"]=="outside" and "unit" not in d and "index" not in d
    for body in [{},[1,2],dict(obj,latitude=91),dict(obj,longitude="inf")]:
        assert client.post("/api/probe",headers=HEAD,json=body).status_code==400
    assert client.post("/api/probe?zone=Unknown",headers=HEAD,json=obj).status_code==400
    assert client.get("/api/state").get_json()["summary"]["version"]=="S01"
