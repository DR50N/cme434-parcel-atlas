"""Optional acquisition step. Uses AWS during preparation. No listing data is transmitted.
Fetch the 9 Sep 2026 pass via public Level-2A COGs and align a 40 m working mosaic.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import time

import numpy as np
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.windows import from_bounds
from rasterio.transform import from_origin

TILES = ["36TVL", "36TWL", "36TVM", "36TWM"]
BANDS = ["B02", "B03", "B04", "B08", "B11", "B12", "SCL"]
SHAPE = (2200, 2250)
LEFT, TOP, PITCH = 423360, 4604160, 40
TRANSFORM = from_origin(LEFT, TOP, PITCH, PITCH)
BASE = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/36/T"


def fetch(job):
    folder, tile, band = job
    out = folder / f"{tile}-{band}.npz"
    if out.is_file():
        return
    idx = 0 if tile.startswith("36TV") else 1
    url = f"{BASE}/{tile[-2:]}/2026/9/S2A_{tile}_20260909_{idx}_L2A/{band}.tif"
    # Each read uses the appropriate COG overview. Restrict the footprint of the outer tiles.
    with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="75",
                 GDAL_HTTP_MAX_RETRY="2", GDAL_HTTP_RETRY_DELAY="2"):
        with rio.open(url) as src:
            assert src.crs.to_epsg() == 32636
            b = src.bounds
            x0 = max(0, int(np.ceil((b.left - LEFT) / PITCH)))
            x1 = min(SHAPE[1], int(np.floor((b.right - LEFT) / PITCH)))
            y0 = max(0, int(np.ceil((TOP - b.top) / PITCH)))
            y1 = min(SHAPE[0], int(np.floor((TOP - b.bottom) / PITCH)))
            win = from_bounds(LEFT + x0*PITCH, TOP - y1*PITCH, LEFT + x1*PITCH, TOP - y0*PITCH, src.transform)
            a = src.read(1, window=win, out_shape=(y1-y0, x1-x0),
                         resampling=Resampling.nearest if band == "SCL" else Resampling.bilinear)
            if not a.any():
                raise ValueError(f"Empty read {url}")
            np.savez_compressed(out, values=a, x=x0, y=y0)
            print(tile, band, a.shape, np.percentile(a, [1, 50, 99]).round(1), flush=True)


def retry(job):
    for attempt in range(3):
        try:
            return fetch(job)
        except (OSError, rio.errors.RasterioError, ValueError) as err:
            if attempt == 2:
                raise
            print(job[1:], type(err).__name__, str(err)[:150], flush=True)
            time.sleep(2 ** attempt)


def acquire(folder):
    folder.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(retry, [(folder, tile, band) for tile in TILES for band in BANDS]))
    target = folder / "sentinel_20260909.tif"
    with rio.open(target, "w", driver="GTiff", height=SHAPE[0], width=SHAPE[1],
                  count=len(BANDS), dtype="uint16", crs=32636, transform=TRANSFORM,
                  tiled=True, compress="deflate", predictor=2, nodata=0) as dst:
        for i, band in enumerate(BANDS, 1):
            values = np.zeros(SHAPE, dtype="uint16")
            for tile in TILES[::-1]:
                with np.load(folder / f"{tile}-{band}.npz") as m:
                    a, x, y = m["values"], int(m["x"]), int(m["y"])
                    region = values[y:y+a.shape[0], x:x+a.shape[1]]
                    np.copyto(region, a, where=a > 0)
            if band == "B04" and np.median(values) > 1000:
                raise ValueError("Unexpected red DN distribution. Recheck BOA offset before use.")
            dst.write(values, i)
            dst.set_band_description(i, band)
        dst.update_tags(acquired="2026-09-09", provider="Copernicus Sentinel-2A L2A via AWS",
                        note="Modified Copernicus Sentinel data 2026. COG BOA offset already applied.")
    print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workdir", type=Path)
    acquire(parser.parse_args().workdir)
