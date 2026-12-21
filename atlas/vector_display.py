"""Scale-dependent offline vectors for the map only, independent of model inputs."""
from __future__ import annotations

import json
import math
from pathlib import Path
from threading import Lock

import numpy as np
import pyogrio
import shapely as sh

from .intake import Invalid


MIN_ZOOM = {
    "forest": 10.5, "grass": 12, "residential": 10.5, "industrial": 10.5,
    "park": 12, "water": 10.5, "river": 10.5, "stream": 11.5, "rail": 10.5,
    "major": 10.5, "primary": 10.5, "secondary": 10.5, "tertiary": 11,
    "street": 13, "service": 14, "track": 12, "path": 14,
    "village": 10.5, "suburb": 11.5, "neighbourhood": 13, "hamlet": 12.5, "poi": 14,
    "building": 15,
}


def _viewport(west, south, east, north, zoom):
    try:
        west, south, east, north, zoom = map(float, (west, south, east, north, zoom))
    except (TypeError, ValueError, OverflowError) as err:
        raise Invalid("Use numeric bounds and zoom.") from err
    if not (-180 <= west < east <= 180 and -85 <= south < north <= 85 and 10.5 <= zoom <= 19):
        raise Invalid("Use west, south, east, north in degrees and a detail zoom from 10.5 to 19.")
    # Map distance in degrees per CSS pixel at the requested Leaflet zoom.
    dx = 360 / (256 * 2**zoom)
    dy = dx * math.cos(math.radians((south+north)/2))
    if (east-west) / dx > 6800 or (north-south) / dy > 6800:
        raise Invalid("Request a smaller viewport at this zoom.")
    return (west, south, east, north), zoom, dx, dy


def _features(geometries, attributes, bounds, digits, tolerance=0):
    """Retain holes, split clipped parts and suppress degenerate fragments."""
    if not len(geometries):
        return []
    clipped = sh.clip_by_rect(geometries, *bounds)
    # The fast rectangular clip can give a malformed polygon at a concave boundary.
    # In that case redo only those intersections with the full topological operator.
    bad = ~sh.is_valid(clipped)
    if np.any(bad):
        clipped[bad] = sh.intersection(geometries[bad], sh.box(*bounds))
    parts, originals = sh.get_parts(clipped, return_index=True)
    if not len(parts):
        return []
    if tolerance:
        parts = sh.simplify(parts, tolerance, preserve_topology=False)
    parts, indices = sh.get_parts(parts, return_index=True)
    originals = originals[indices]
    # At coarse scales a tiny closed road loop can collapse to one coordinate.
    keep = ((sh.get_type_id(parts) == sh.get_type_id(geometries[originals]))
            & ~sh.is_empty(parts) & sh.is_valid(parts))
    parts, originals = parts[keep], originals[keep]
    if not len(parts):
        return []
    # The rounding affects display only. Keep full coordinates if rounding breaks topology.
    snapped = sh.transform(parts, lambda xy: np.round(xy, digits))
    bad = ~sh.is_valid(snapped)
    snapped[bad] = parts[bad]
    coordinates = json.loads("[" + ",".join(sh.to_geojson(snapped)) + "]")
    return [dict(type="Feature", properties=attributes[i], geometry=g)
            for i, g in zip(originals, coordinates)]


class VectorDisplay:
    """Spatially index OSM once. Read the larger ML building population only for close views."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self._lock = Lock()
        self._index = None

    @property
    def available(self):
        return all((self.folder / name).is_file() for name in ("context.gpkg", "footprints.gpkg"))

    def _load_context(self):
        with self._lock:
            if self._index is not None:
                return
            frame = pyogrio.read_dataframe(self.folder/"context.gpkg", layer="context")
            self._geometry = frame.geometry.to_numpy()
            self._properties = []
            for row in frame.itertuples():
                fields = {"kind": row.kind}
                for field in ("name", "ref", "bridge", "tunnel"):
                    value = getattr(row, field)
                    if value:
                        fields[field] = value
                self._properties.append(fields)
            self._zoom = np.array([MIN_ZOOM[k] for k in frame.kind])
            self._area = sh.area(self._geometry)
            self._length = sh.length(self._geometry)
            self._index = sh.STRtree(self._geometry)

    def read(self, west, south, east, north, zoom):
        bounds, z, dx, dy = _viewport(west, south, east, north, zoom)
        if not self.available:
            raise Invalid("The offline street and footprint layers are unavailable.")
        self._load_context()
        hits = self._index.query(sh.box(*bounds))
        area, length = self._area[hits], self._length[hits]
        # Suppress polygons smaller than about 12 square pixels and very short line fragments.
        visible = ((self._zoom[hits] <= z) & ((area == 0) | (area >= 12*dx*dy))
                   & ((length == 0) | (length >= dy*1.5)))
        hits = np.sort(hits[visible])
        features = _features(self._geometry[hits], [self._properties[i] for i in hits],
                             bounds, 5 if z < 13 else 6 if z < 16 else 7, dy*.6)
        if z >= MIN_ZOOM["building"]:
            roofs = pyogrio.read_dataframe(self.folder/"footprints.gpkg", layer="footprints",
                                           bbox=bounds, columns=[]).geometry.to_numpy()
            features.extend(_features(roofs, [{"kind": "building"}]*len(roofs), bounds, 7))
        return {"type": "FeatureCollection", "features": features}
