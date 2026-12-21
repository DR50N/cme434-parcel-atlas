"""Local-only display assets. The 30 m surface also supplies the offline 80 m terrain features."""
from functools import cached_property, lru_cache
import gzip
import io
import json
import numpy as np
from PIL import Image
import rasterio as rio
from rasterio.features import geometry_mask
from rasterio.transform import from_bounds, from_origin
from rasterio.enums import Resampling
from rasterio.warp import reproject
from scipy.ndimage import gaussian_filter
from flask import request, Response, send_file
from .config import ROOT, CRS, RASTER
from .cartography import CUTS, ELEV_CUTS, RELIEF, painted
from .intake import Invalid, one_of
from .valuation import layer_values

FOLDER=ROOT/"data"/"display"
SIDE=3200
AFFINE=from_origin(421000,4608000,30,30)
WORLDSIZE=40075016.68557849


def encoded(a,quality=91):
    f=io.BytesIO()
    Image.fromarray(a).save(f,'JPEG',quality=quality,subsampling=0)
    return f.getvalue()


def grid_codes(geo,grid,group):
    """Low 3 bits hold the native band. Bit 3 marks weak support and bit 4 the mask."""
    band=1+np.digitize(np.asarray(grid['index'],dtype=np.float32),CUTS)
    hide={'all':np.zeros_like(band,bool),'low':band>2,'middle':(band<3)|(band>4),'high':band<5}[group]
    vals=band | (grid["weak"].astype("uint8")<<3) | (hide.astype("uint8")<<4)
    return layer_values(geo,vals,0).astype('uint8')


def shade(a,pitch):
    north,east=np.gradient(gaussian_filter(a.astype("float32"),.95),pitch,pitch)
    return np.clip((.76+.73*(north+east))/np.sqrt(1+1.7*(north*north+east*east)),0,1.05)


def window():
    try:
        w,h=[int(request.args[k]) for k in ('w','h')]
        a,b,c,d=[float(request.args[k]) for k in ('l','b','r','t')]
        if not (16<=w<=2600 and 16<=h<=2200 and w*h<=4200000 and
                1500000<a<c<5700000 and 3000000<b<d<7200000 and min(c-a,d-b)>=35):
            raise ValueError
    except (ValueError,KeyError,OverflowError):
        raise Invalid("Check display bounds and image dimensions.") from None
    return (h,w),from_bounds(a,b,c,d,w,h)


class Display:
    def __init__(self,geo):
        self.geo=geo

    @cached_property
    def vectors(self):
        from .vector_display import VectorDisplay
        return VectorDisplay(FOLDER)

    @cached_property
    def dsm(self):
        with rio.open(FOLDER/'surface.tif') as src:
            if src.crs.to_epsg()!=CRS or src.transform!=AFFINE or src.shape!=(SIDE,SIDE):
                raise Invalid("Unexpected 3D raster alignment. Use the 2D map.")
            z=src.read(1)
        if (z==-32768).any(): raise Invalid("Incomplete 3D coverage. Use the 2D map.")
        return z.astype('<i2')

    @cached_property
    def course(self):
        return self.geo.data[list(RASTER).index('elevation_m')].astype('<i2')

    @cached_property
    def light(self):
        return np.rint(255*np.minimum(1,shade(self.dsm,300))).astype('uint8')

    @lru_cache(1)
    def mesh(self):
        mask=geometry_mask([self.geo.area],(SIDE,SIDE),AFFINE,invert=True)
        return gzip.compress(self.dsm.tobytes()+mask.astype('uint8').tobytes()+self.course.tobytes(),compresslevel=2)

    @lru_cache(1)
    def rgb(self):
        with rio.open(FOLDER/'rgb.tif') as src:
            return encoded(src.read(out_shape=(3,2400,2400),resampling=Resampling.average).transpose(1,2,0),93)

    def image(self,kind,shape,transform):
        def read(a,affine,method=Resampling.bilinear,fill=0):
            # Keep valid brightness values (including 194 and 234) distinct
            # from the margin. A byte channel has no spare code for NoData.
            dst=np.empty(shape,dtype='int16')
            reproject(a,dst,src_crs=CRS,src_transform=affine,dst_crs=3857,dst_transform=transform,
                      dst_nodata=-32768,resampling=method,num_threads=1)
            if fill==-32768:
                return dst
            dst[dst==-32768]=fill
            return dst.astype('uint8')
        if kind=='satellite':
            with rio.open(FOLDER/'rgb.tif') as src:
                # Never infer extra texture from a magnified 10 m pixel.
                method=Resampling.nearest if transform.a<8 else Resampling.bilinear
                return encoded(np.stack([read(rio.band(src,i),src.transform,method,234) for i in (1,2,3)],axis=2))
        if kind=="terrain":
            dem=read(self.course,self.geo.affine,Resampling.nearest,-32768)
            col=painted(dem,RELIEF,np.array(ELEV_CUTS)*10)
            light=read(np.rint(shade(self.course,800)*235).astype('uint8'),self.geo.affine)
            col=np.clip(col*(.69+.40*light[...,None]/200),0,255).astype("uint8")
            col[dem==-32768]=[239,239,235]
            return encoded(col)
        light=read(self.light,AFFINE,fill=194).astype('float32')
        # Desaturated illumination carries relief where OSM has sparse coverage.
        scale=transform.a
        elev=read(self.dsm,AFFINE,fill=-32768)
        tone=(light-194)*(.22 if scale<50 else .17)
        col=np.array([238,239,234])+tone[...,None]
        if 0<scale<42:
            # Linearly located contours on the display surface, never parcel boundaries.
            h=elev.astype('float32')*.1
            interval=100 if scale>=12 else 50 if scale>=4 else 20
            slope=np.hypot(*np.gradient(h))
            delta=np.abs(np.remainder(h+interval*.5,interval)-interval*.5)
            intensity=np.clip(1-delta/np.maximum(slope,.2),0,1)*np.clip(slope,0,1)
            intensity[(elev==-32768)|(slope>150)]=0
            col-=intensity[...,None]*np.array([18,23,28])
        return encoded(np.clip(col,0,255).astype("uint8"))


def register_display(app,geo,workspace,selected_grid):
    art=Display(geo)
    def packed(blob):
        return Response(blob,mimetype="application/octet-stream",headers={"Content-Encoding":"gzip"})
    def unavailable():
        return Response("Local display data unavailable. Use the 2D overview.",status=503,mimetype="text/plain")

    @app.get("/api/display/relief")
    def relief():
        try: return packed(art.mesh())
        except (OSError,rio.errors.RasterioError,Invalid): return unavailable()

    @app.get("/api/display/texture.jpg")
    def texture():
        try: return Response(art.rgb(),mimetype="image/jpeg")
        except (OSError,rio.errors.RasterioError): return unavailable()

    @app.get("/api/display/raster/<kind>.jpg")
    def raster(kind):
        kind=one_of(kind,'Map',['terrain','satellite','paper'])
        try: return Response(art.image(kind,*window()),mimetype="image/jpeg")
        except (OSError,rio.errors.RasterioError): return unavailable()

    @app.get("/api/display/detail.jpg")
    def native_texture():
        try:
            x,y=int(request.args["x"]),int(request.args["y"])
            if not(0<=x<=7552 and 0<=y<=7552): raise ValueError
        except (KeyError,ValueError):
            raise Invalid("Choose a texture window within the local image.") from None
        try:
            with rio.open(FOLDER/'rgb.tif') as src:
                a=src.read(window=rio.windows.Window(x,y,2048,2048))
            return Response(encoded(a.transpose(1,2,0),94),mimetype="image/jpeg")
        except (OSError,rio.errors.RasterioError): return unavailable()

    @app.get("/api/display/cells")
    def cells():
        group=one_of(request.args.get("group","all"),"Class",["all","low","middle","high"])
        state=workspace()
        with state.lock:
            resp=packed(gzip.compress(grid_codes(geo,selected_grid(state),group).tobytes(),compresslevel=2))
            resp.headers["X-Model-Version"]=state.active.summary["version"]
            resp.headers["X-Model-Revision"]=str(state.revision)
            return resp

    @app.get("/api/display/vectors")
    def vectors():
        try: args=[float(request.args[k]) for k in ('west','south','east','north','zoom')]
        except (KeyError,ValueError): raise Invalid("Missing window extent.") from None
        try:
            if not (FOLDER/'context.gpkg').is_file(): return unavailable()
            content=art.vectors.read(*args)
            body=json.dumps(content,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf8")
            return Response(gzip.compress(body,compresslevel=2),mimetype='application/json',
                            headers={'Content-Encoding':'gzip'})
        except (OSError,ImportError): return unavailable()

    @app.get("/notices")
    def notices():
        return send_file(FOLDER/'NOTICE.md',mimetype="text/plain;charset=utf-8")

    @app.get("/licence/footprints")
    def footprints_licence():
        return send_file(FOLDER/'CDLA-Permissive-2.0.txt',mimetype="text/plain;charset=utf-8")
