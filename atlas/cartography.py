"""Offline cartography. Resample only after analysis, for display in Leaflet's Web Mercator."""
from __future__ import annotations
from functools import lru_cache
import io
import json

import numpy as np
from PIL import Image
import rasterio as rio
from rasterio.features import geometry_mask
from rasterio.transform import array_bounds, from_bounds
from rasterio.warp import reproject, transform_bounds
from rasterio.enums import Resampling
from scipy import ndimage as ndi
from pyproj import Transformer

from .config import CRS, RASTER
from .valuation import layer_values

SCREEN_COLORS = ["#164a60","#2e7281","#87b2ae","#d5d6b9","#dfb577","#c37a4c","#923f36"]
COLORS = ["#0c565d","#268480","#83b99f","#dfdca0","#efb764","#e37b43","#ab422f"]
CUTS = [75,90,100,115,140,190]
LISA = {"HH":"#c0392b","LL":"#20618f","HL":"#e28a34","LH":"#6a4daa","NS":"#81928f"}
SUPPORT = ["#216960","#daad68"]
RELIEF = ["#56988c","#b4c8a6","#e6d29c","#b49671","#775d4d"]
ELEV_CUTS = [400,800,1200,1600]
EXTENT = 1450


def rgb(hexcolor):
    return list(bytes.fromhex(hexcolor[1:]))


def painted(data,palette,cuts):
    return np.array([rgb(c) for c in palette],dtype=np.uint8)[np.digitize(data,cuts)]


def shade(elevation,pitch=80.):
    # Illumination from northwest, vertical exaggeration for a readable province-scale map.
    dy,dx=np.gradient(ndi.gaussian_filter(elevation.astype("float32"),.8),pitch,pitch)
    r=1/np.sqrt(1+4*(dx*dx+dy*dy))
    light=(.65+1.05*(dx+dy))*r
    return np.clip(.82+.29*light,.63,1.12)


def png(image):
    out=io.BytesIO()
    Image.fromarray(image).save(out,format="PNG",compress_level=3)
    return out.getvalue()


class Cartography:
    def __init__(self, geo):
        self.geo=geo
        self.elev=geo.data[list(RASTER).index("elevation_m")]/RASTER["elevation_m"]
        self.lighting=shade(self.elev)
        self.mask=geometry_mask([geo.area],self.elev.shape,geo.affine,invert=True)
        bounds=array_bounds(*self.elev.shape, geo.affine)
        self.web_bounds=transform_bounds(CRS,3857,*bounds,densify_pts=30)
        l,b,r,t=self.web_bounds
        self.shape=(round(EXTENT*(t-b)/(r-l)),EXTENT)
        self.web_transform=from_bounds(*self.web_bounds,self.shape[1],self.shape[0])
        w,s,e,n=transform_bounds(3857,4326,*self.web_bounds)
        self.leaflet_bounds=[[s,w],[n,e]]
        self.border=json.loads((geo.folder/"boundary.geojson").read_text(encoding="utf8"))
        self.towns=json.loads((geo.folder/"towns.geojson").read_text(encoding="utf8"))
        self.context=json.loads((geo.folder/"context.geojson").read_text(encoding="utf8"))
        self.web_mask=self.to_web(self.mask.astype(np.uint8),geo.affine)>0
        self.web_light=self.to_web(self.lighting,geo.affine,True)
        # Map exact grid centres by nearest neighbour. Edge alpha stays transparent outside the polygon.

    def to_web(self,src,transform,smooth=False):
        result=np.zeros(self.shape,dtype=src.dtype)
        reproject(src,result,src_transform=transform,src_crs=CRS,dst_transform=self.web_transform,
                  dst_crs=3857,resampling=Resampling.bilinear if smooth else Resampling.nearest)
        return result

    @lru_cache(maxsize=3)
    def background(self,kind):
        if kind=="satellite":
            with rio.open(self.geo.folder/"sentinel_rgb.tif") as src:
                color=np.stack([self.to_web(channel,src.transform,True) for channel in src.read()],axis=-1)
        else:
            elev=self.to_web(self.elev,self.geo.affine,True)
            if kind=="terrain":
                color=painted(elev,RELIEF,ELEV_CUTS)
            else:
                color=np.full((*self.shape,3),215,dtype=np.uint8)
                color[:,:,1]=225
                color[:,:,2]=211
            color=np.clip(color*self.web_light[...,None],0,255).astype(np.uint8)
        return png(np.dstack((color,self.web_mask.astype("uint8")*255)))

    def overlay(self,grid,kind,value_class="all",palette=None):
        geo=self.geo
        idx=self.to_web(layer_values(geo,grid["index"],-1),geo.transform)
        visible=self.web_mask & (idx>0)
        if value_class=="low":
            visible &= idx<90
        elif value_class=="middle":
            visible &= (idx>=90)&(idx<115)
        elif value_class=="high":
            visible &= idx>=115
        if kind=="support":
            weak=self.to_web(layer_values(geo,grid["weak"],0),geo.transform)
            color=painted(weak,SUPPORT,[.5])
        else:
            color=painted(idx,palette or COLORS,CUTS)
        color=np.clip(color*self.web_light[...,None],0,255).astype(np.uint8)
        return png(np.dstack((color,visible.astype("uint8")*255)))
