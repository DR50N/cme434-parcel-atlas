"""Parallel projection of the real GLO-30 elevation raster, looking north from 30° above the horizon.
Exaggeration is 5×. The cut face is illustrative and carries no geological information.
"""
from pathlib import Path
import argparse
import numpy as np
from scipy.ndimage import zoom, gaussian_filter, distance_transform_edt
from PIL import Image
from rasterio.features import geometry_mask
from atlas.config import RASTER, OUT, LAYERS
from atlas.geo import Geography
from atlas.pipeline import reopen
from atlas.cartography import COLORS, CUTS, painted
from atlas.valuation import layer_values


def relief(geo,run,dest):
    z=geo.data[list(RASTER).index("elevation_m")].astype(np.float32)/10
    land=geometry_mask([geo.area],z.shape,geo.affine,invert=True)
    idx=layer_values(geo,run.grid["index"])
    # Border samples need a colour when nearest 160 m centre is just outside.
    valid=np.isfinite(idx)
    idx=idx[tuple(distance_transform_edt(~valid,return_distances=False,return_indices=True))]
    a=np.repeat(np.repeat(idx,2,axis=0),2,axis=1)[:z.shape[0],:z.shape[1]]
    dy,dx=np.gradient(gaussian_filter(z,.68),80,80)
    light=(.78+1.58*(dx+dy))/np.sqrt(1+5.7*(dx*dx+dy*dy))
    light=np.clip(.61+.55*light,.43,1.20)
    colors=painted(a,COLORS,CUTS)
    k=4
    depth=.5
    scale=5*np.cos(np.pi/6)*k/80
    # Sample the 80 m model on a finer display grid. No new elevation observations.
    heights=zoom(z,(2,k),order=1,grid_mode=True,mode="nearest")
    intensity=zoom(light,(2,k),order=1,grid_mode=True,mode="nearest")
    w=heights.shape[1]
    h=heights.shape[0]
    output=np.zeros((h+800,w,4),dtype=np.uint8)
    x=np.arange(w)
    start=round(float(z.max())*scale)+20
    for i in range(h):
        r=i//2
        m=land[r].repeat(k)
        if not m.any():continue
        # Back-to-front visibility. The last strip at a polygon edge descends to the base.
        col=colors[r].repeat(k,axis=0)
        y=start+i-np.rint(heights[i]*scale).astype(int)
        y1=start+i+1-np.rint(heights[min(i+1,h-1)]*scale).astype(int)
        inside=(land[(i+1)//2].repeat(k) if i+1<h else np.zeros(w,dtype=bool))
        face=m & ~inside
        if face.any():
            xp=x[face]
            base=start+i+40
            y0=y[face]
            height=base-y0
            difference=np.arange(0,max(1,height.max()))[:,None]
            yp=y0+difference
            ib,jb=np.nonzero(yp<base)
            # A shaded cut and a fine edge separate the planimetric surface from its support.
            shadow=np.clip(.54+.48*intensity[i,face][jb],.53,1.02)
            tint=(1-.29*ib/np.maximum(height[jb],1))*shadow
            output[yp[ib,jb],xp[jb],:3]=(tint[:,None]*[90,99,89]).astype('uint8')
            output[yp[ib,jb],xp[jb],3]=255
        dxs=np.maximum(1,y1-y)
        fc=np.clip(col*intensity[i,:,None],0,255).astype('uint8')
        for step in range(int(dxs[m].max())):
            here=m&(dxs>step)
            output[y[here]+step,x[here],:3]=fc[here]
            output[y[here]+step,x[here],3]=255
    figure=Image.fromarray(output)
    l,t,r,b=figure.getbbox()
    panel=figure.crop((l-4,t-4,r+4,b+4))
    dest.mkdir(parents=True,exist_ok=True)
    for width,name in [(3100,"terrain_perspective"),(910,"terrain_preview")]:
        view=panel.resize((width,round(width*panel.height/panel.width)),Image.Resampling.LANCZOS)
        view.save(dest/(name+".png"),optimize=True)
    print(f"Rendered {run.summary['version']}  /  {panel.width} by {panel.height} before antialiasing")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--run",type=Path,default=OUT/"simulation")
    ap.add_argument("--layers",type=Path,default=LAYERS)
    ap.add_argument("--dest",type=Path,required=True)
    args=ap.parse_args()
    geo=Geography(args.layers)
    relief(geo,reopen(geo,args.run),args.dest)
