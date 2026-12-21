"""Optional preparation. Subset open ESA WorldCover v200 tiles on S3 to the study rectangle."""
from pathlib import Path
import sys
import numpy as np
import rasterio as rio
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds
from rasterio.transform import from_origin
from rasterio.enums import Resampling


def acquire(folder):
    folder.mkdir(exist_ok=True, parents=True)
    grid = np.zeros((8800, 9000), np.uint8)
    trans = from_origin(423360, 4604160, 10, 10)
    bounds = transform_bounds(32636, 4326, 423260, 4516060, 513460, 4604260)
    for lon in (30, 33):
        file = f"ESA_WorldCover_10m_2021_v200_N39E0{lon}_Map.tif"
        url = f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/{file}"
        with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="60",
                     GDAL_HTTP_MAX_RETRY="2", GDAL_HTTP_RETRY_DELAY="2"):
            with rio.open(url) as s:
                win = from_bounds(*bounds, s.transform).round_offsets().round_lengths()
                win = win.intersection(rio.windows.Window(0, 0, s.width, s.height))
                x = s.read(1, window=win)
                print(file, x.shape, np.unique(x))
                reproject(x, grid, src_transform=s.window_transform(win), src_crs=s.crs,
                          dst_transform=trans, dst_crs=32636, src_nodata=0, dst_nodata=0,
                          resampling=Resampling.nearest, init_dest_nodata=False)
    if (grid == 0).mean() > .001:
        raise ValueError("Unexpected gaps in land cover")
    with rio.open(folder/"cover_2021.tif", "w", driver="GTiff", height=8800, width=9000, count=1,
                  dtype="uint8", crs=32636, transform=trans, nodata=0, tiled=True, compress="deflate") as d:
        d.write(grid, 1)
        d.set_band_description(1, "ESA WorldCover 2021 v200")
        d.update_tags(source="ESA WorldCover project 2021, CC BY 4.0, reprojected to UTM 36N")


if __name__ == "__main__":
    acquire(Path(sys.argv[1]))
