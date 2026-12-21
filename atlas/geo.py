"""Single source of feature extraction for training, map cells, uploads and point queries."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from functools import cached_property

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
import rasterio as rio
from scipy.ndimage import map_coordinates
import shapely as sh

from .config import ACCESS, CRS, GRID, LAYERS, RASTER, SPATIAL

TO_XY = Transformer.from_crs(4326, CRS, always_xy=True)
TO_LL = Transformer.from_crs(CRS, 4326, always_xy=True)


def digest_files(paths):
    digest = hashlib.sha256()
    for path in paths:
        digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def block_ids(x, y, side):
    return np.floor(np.asarray(x)/side).astype(int)*10000 + np.floor(np.asarray(y)/side).astype(int)


class Geography:
    def __init__(self, folder=LAYERS):
        self.folder = Path(folder)
        self.sources = json.loads((self.folder/"sources.json").read_text(encoding="utf8"))
        self.hash = digest_files([self.folder/p for p in
            ("boundary.geojson","features.tif","access.gpkg","dem_valid.tif","sources.json")])
        self.area = gpd.read_file(self.folder/"boundary.geojson").to_crs(CRS).geometry.iloc[0]
        if not self.area.is_valid or self.area.is_empty:
            raise ValueError("Invalid provincial polygon")
        sh.prepare(self.area)
        self.vectors = gpd.read_file(self.folder/"access.gpkg",layer="access")
        if self.vectors.crs.to_epsg() != CRS:
            raise ValueError("Expected projected access layer in UTM 36N")
        self.trees = {}
        for field, kind in ACCESS.items():
            if kind == "centre":
                g = self.vectors.loc[self.vectors.place == "Karabük"]
            else:
                g = self.vectors.loc[self.vectors.kind == kind]
            if g.empty:
                raise ValueError(f"Missing {kind} layer")
            self.trees[field] = sh.STRtree(g.geometry.to_numpy())
        with rio.open(self.folder/"features.tif") as src:
            if (list(src.descriptions) != list(RASTER) or src.crs.to_epsg() != CRS or
                json.loads(src.tags()["multipliers"]) != RASTER):
                raise ValueError("Unexpected raster schema")
            self.affine = src.transform
            self.data = src.read()
            self.width, self.height = src.width, src.height
        with rio.open(self.folder/"dem_valid.tif") as src:
            if src.transform != self.affine or src.shape != (self.height,self.width):
                raise ValueError("Misaligned DEM coverage mask")
            self.coverage = src.read(1)
        self.side = GRID
        self.transform = from_origin(self.affine.c, self.affine.f, GRID, GRID)
        self.shape = (int(np.ceil(self.height*self.affine.a/GRID)),int(np.ceil(self.width*self.affine.a/GRID)))
        self.mask = geometry_mask([self.area], self.shape, self.transform, invert=True)

    def contains(self, x, y):
        return sh.intersects_xy(self.area, x, y)

    def project(self, lon, lat):
        # Separate scalar calls from vector calls for pyproj's axis-safe transformer.
        if np.ndim(lon)==0 and np.ndim(lat)==0:
            x, y = TO_XY.transform(float(lon), float(lat))
        else:
            x, y = TO_XY.transform(np.asarray(lon, float), np.asarray(lat, float))
        return np.asarray(x,dtype=float), np.asarray(y,dtype=float)

    def spatial(self, x, y):
        x, y = np.atleast_1d(x).astype(float), np.atleast_1d(y).astype(float)
        if x.shape != y.shape or not np.isfinite(x+y).all() or not np.all(self.contains(x, y)):
            raise ValueError("Location is outside Karabük Province. Enter WGS84 longitude then latitude.")
        col, row = (~self.affine) @ (x,y)
        coords = (row-.5, col-.5)
        result = {}
        for band, (field, scale) in zip(self.data, RASTER.items()):
            result[field] = map_coordinates(band, coords, output="float64", order=1, mode="nearest")/scale
        points = sh.points(x,y)
        for field, tree in self.trees.items():
            # Compute planar distance to the actual geometry, never the bbox or a road centroid.
            _, dist = tree.query_nearest(points, return_distance=True, all_matches=False)
            result[field] = dist
        result["dem_edge"] = map_coordinates(self.coverage, coords, order=0, mode="nearest")==0
        df = pd.DataFrame(result)
        if not np.isfinite(df[SPATIAL]).all().all():
            raise ValueError("Missing spatial features")
        return df

    def locate(self, lon, lat):
        x,y = self.project(float(lon),float(lat))
        one = self.spatial(x,y).iloc[0].to_dict()
        return dict(longitude=float(lon),latitude=float(lat),x=float(x),y=float(y),**one)

    @cached_property
    def grid(self):
        archive = self.folder/"grid_features.npz"
        if archive.exists():
            with np.load(archive, allow_pickle=False) as a:
                if (str(a["digest"]) == self.hash and int(a["step"]) == self.side
                        and a["columns"].tolist() == ["x","y"]+SPATIAL+["dem_edge"]
                        and len(a["features"]) == self.mask.sum()):
                    return pd.DataFrame(a["features"], columns=a["columns"])
        rows, cols = np.nonzero(self.mask)
        x, y = self.transform @ (cols+.5,rows+.5)
        table = self.spatial(x,y)
        table.insert(0,"y",y)
        table.insert(0,"x",x)
        return table

    def save_grid(self):
        grid = self.grid
        np.savez_compressed(self.folder/"grid_features.npz",digest=self.hash,step=self.side,
                            features=grid.to_numpy(dtype=np.float64),columns=np.array(grid.columns,dtype=str))
        print(f"{len(grid):,} cells at {self.side} m, UTM 36N")


if __name__ == "__main__":
    geography = Geography()
    geography.save_grid()
    print(geography.locate(32.623,41.196))
