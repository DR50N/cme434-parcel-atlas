"""Build the optional 40 m comparison image offline with the GIS environment."""
from pathlib import Path
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import Window
from PIL import Image
from .server import LAY, step, xmin, ymax, width, height, HERE

with rasterio.open(LAY.parent/'display'/'rgb.tif') as src:
    assert src.crs.to_epsg()==32636 and src.res==(10,10)
    left,top=xmin-step/2,ymax+step/2
    row,col=src.index(left,top)
    assert src.xy(row,col,offset='ul')==(left,top)
    window=Window(col,row,width*16,height*16)
    assert col+window.width<=src.width and row+window.height<=src.height
    pixels=src.read(window=window,out_shape=(3,height*4,width*4),resampling=Resampling.average)
    Image.fromarray(pixels.transpose(1,2,0)).save(HERE/'sentinel.jpg',quality=90,subsampling=0,optimize=True)
