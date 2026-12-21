"""Create A3 map plates with UTM ticks, reference symbols and separate terrain and price legends."""
from __future__ import annotations
import argparse
import json
import textwrap
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import to_rgb
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, Polygon
import matplotlib.patheffects as pe
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
import numpy as np
import rasterio as rio
from rasterio.features import geometry_mask
from rasterio.transform import array_bounds
from scipy.ndimage import gaussian_filter

from atlas.config import (CRS, LAYERS, OUT, RASTER, ROOT, STUDENT, SUPERVISOR, TITLE, PRETTY)
from atlas.geo import Geography
from atlas.cartography import COLORS,CUTS,LISA,SUPPORT,RELIEF,ELEV_CUTS,painted,shade
from atlas.pipeline import reopen
from atlas.valuation import layer_values

PAPER="#fbfaf5"
INK="#143b36"
MUTED="#465f59"
LINE="#b6c6bd"
RUST="#a24522"
GOLD="#e3a150"
FOLD=["#1d6b69","#d78249","#8876a2","#96ad67","#5289ae"]
DENSITY=["#dadfd5","#bfd9ce","#77b4a7","#397d79","#12483e"]
NAMES=["rgb","elevation","density","fold","value","index","lisa","support"]
EXT=(416000,522000,4507000,4613000)
W,H=420/25.4,297/25.4
FX=ROOT/"static"/"vendor"
matplotlib.rcParams.update({"pdf.fonttype":42,"ps.fonttype":42,"axes.unicode_minus":False,"savefig.dpi":205})


def fonts(temp):
    mats={}
    for family,weight in (("Manrope",500),("Manrope",780),("Newsreader",535)):
        raw=TTFont(str(FX/(family+".ttf")))
        axes={axis.axisTag:(weight if axis.axisTag=="wght" else 32) for axis in raw["fvar"].axes}
        f=instantiateVariableFont(raw,axes,inplace=True)
        path=Path(temp)/(family+str(weight)+".ttf")
        f.save(path)
        mats["serif" if family=="Newsreader" else ("bold" if weight>650 else "sans")]=FontProperties(fname=str(path))
    return mats


def stroke(width=2.8):
    return [pe.withStroke(linewidth=width, foreground=PAPER,alpha=.96)]


def label(fig,f,x,y,s,sz=12,color=INK,k="sans",**kw):
    return fig.text(x,y,s,fontproperties=f[k],fontsize=sz,color=color,va="top",**kw)


def line(fig,x0,y0,x1,y1,color=LINE,w=.8):
    fig.add_artist(Line2D([x0,x1],[y0,y1],transform=fig.transFigure,color=color,lw=w))


def rect(fig,x,y,w,h,c):
    fig.add_artist(Rectangle((x,y),w,h,facecolor=c,edgecolor="none",transform=fig.transFigure))


def raster_images(g,run):
    el=g.data[list(RASTER).index("elevation_m")].astype(float)/10
    inside=geometry_mask([g.area],el.shape,g.affine,invert=True)
    with rio.open(g.folder/"sentinel_rgb.tif") as src:
        rgb=np.moveaxis(src.read(),0,-1)
        mask=geometry_mask([g.area],src.shape,src.transform,invert=True)
    images={"rgb":np.dstack([rgb,mask.astype("uint8")*255])}
    light=shade(el)
    def tint(a,mask=inside,illum=light):
        return np.dstack([np.clip(a*illum[...,None],0,255).astype("uint8"),mask.astype("uint8")*255])
    images["elevation"]=tint(painted(el,RELIEF,ELEV_CUTS))
    images["neutral"]=tint(np.broadcast_to(np.array([219,228,212]),(*el.shape,3)))
    for kind,field,palette,cut in [("value","index",COLORS,CUTS),("support","weak",SUPPORT,[.5])]:
        values=layer_values(g,run.grid[field],-1)
        base=painted(values,palette,cut)
        col=base.repeat(2,0).repeat(2,1)[:el.shape[0],:el.shape[1]]
        coverage=g.mask.repeat(2,0).repeat(2,1)[:el.shape[0],:el.shape[1]]
        images[kind]=tint(col,coverage&inside)
    images["index"]=images["value"]
    return images


def locator(fig,f,g,pos):
    ax=fig.add_axes(pos,facecolor="none")
    turkey=gpd.read_file(g.folder/"locator.geojson").to_crs(3857)
    turkey.plot(ax=ax,color="#d3dfd4",edgecolor="#668176",linewidth=.45)
    centre=gpd.GeoSeries([g.area],crs=CRS).to_crs(3857).iloc[0]
    x,y=centre.centroid.coords[0]
    ax.scatter([x],[y],s=50,fc=RUST,ec=PAPER,lw=.8)
    ax.axis("off")
    ax.text(.55,.44,"TÜRKİYE",transform=ax.transAxes,ha="center",color=MUTED,fontproperties=f["bold"],fontsize=8)


def draw_map(ax,fig,f,g,run,blocks,kind,imgs,lightweight=False):
    dark=kind=="rgb"
    ax.set_facecolor("#f1f3ed" if not dark else "#e9eee6")
    b=array_bounds(g.height,g.width,g.affine)
    extent=(b[0],b[2],b[1],b[3])
    before=imgs.get(kind,imgs["neutral"])
    ax.imshow(before,extent=extent,origin="upper",interpolation="none",zorder=1)
    if kind=="elevation":
        vectors=g.vectors
        roads=vectors.loc[(vectors.kind=="road")&(vectors.road_type!="tertiary")].clip(g.area)
        rivers=vectors[vectors.kind=="river"].clip(g.area)
        rivers.plot(ax=ax,color="#277cb1",linewidth=1.,zorder=2)
        roads.plot(ax=ax,color=PAPER,lw=2.3,zorder=3)
        roads.plot(ax=ax,color="#894325",lw=1.05,zorder=4)
    if kind in ["fold","density"]:
        if kind=="fold":
            colors=[FOLD[int(n)-1] if np.isfinite(n) else "#e1e6dd" for n in blocks.fold]
        else:
            colors=[DENSITY[int(np.digitize(n,[.000001,.05,.15,.4]))] for n in blocks.points_per_km2]
        blocks.plot(ax=ax,color=colors,edgecolor=PAPER,linewidth=1,alpha=.83,zorder=2)
        ax.scatter(run.listings.x,run.listings.y,s=9,c=INK,lw=.35,ec="white",zorder=6)
    if kind=="lisa":
        for code in ("NS","LL","HH","HL","LH"):
            a=run.listings.loc[run.listings.lisa==code]
            ax.scatter(a.x,a.y,s=22 if code!="NS" else 10,c=LISA[code],ec="white",
                       lw=.55,alpha=1 if code!="NS" else .58,zorder=7 if code!="NS" else 5)
    for piece in getattr(g.area,"geoms",(g.area,)):
        ax.plot(*piece.exterior.xy,color=INK,linewidth=1.1,zorder=5)
    towns=g.vectors.loc[(g.vectors.kind=="town")&g.vectors.within(g.area)]
    for row in towns.itertuples():
        x,y=row.geometry.coords[0]
        cap=row.place=="Karabük"
        size=(13.3 if cap else 11.5) if not lightweight else (16 if cap else 14)
        dx,dy,ha={"Karabük":(-2300,-4000,"right"),"Safranbolu":(1900,3650,"left"),
            "Ovacık":(2500,-2700,"left"),"Eskipazar":(-2400,-3300,"right"),
            "Eflani":(1200,3200,"left"),"Yenice":(-1500,3500,"center")}[row.place]
        ax.plot([x,x+dx*.92],[y,y+dy*.92],color=INK,lw=.6,path_effects=stroke(1.5),zorder=8)
        ax.scatter(x,y,s=50 if cap else 28,marker="s" if cap else "o",ec=PAPER,lw=1.1,c=INK,zorder=9)
        ax.text(x+dx,y+dy,row.place,va="center",ha=ha,color=INK,fontsize=size,
                fontproperties=f["bold"],path_effects=stroke(3.4),zorder=10)
    ax.set_xlabel("");ax.set_ylabel("")
    ax.set_xlim(*EXT[:2]);ax.set_ylim(*EXT[2:]);ax.set_aspect("equal")
    ax.set_xticks(np.arange(430000,521000,15000))
    ax.set_yticks(np.arange(4520000,4611000,15000))
    ax.set_xticklabels([str(int(x/1000)) for x in ax.get_xticks()])
    ax.set_yticklabels([f"{int(y/1000):,}" for y in ax.get_yticks()])
    for item in ax.get_xticklabels()+ax.get_yticklabels():
        item.set_fontproperties(f["sans"]);item.set_fontsize(9.5)
    ax.tick_params(length=3,color="#81988e",labelcolor=MUTED,pad=5)
    for a in ax.spines.values():
        a.set_linewidth(.7);a.set_color("#91a89c")
    ax.set_axisbelow(True);ax.grid(color="#c5d1c6",lw=.5,alpha=.72)
    if lightweight:
        ax.axis("off")
        return
    # The reference is grid north. The distance bar is constructed in projected metres.
    x,y=424800,4595000
    ax.add_patch(Polygon([(x-1850,y),(x,y+6100),(x,y+1600)],facecolor=INK,edgecolor=INK,lw=.85,zorder=11))
    ax.add_patch(Polygon([(x+1850,y),(x,y+6100),(x,y+1600)],facecolor=PAPER,edgecolor=INK,lw=.85,zorder=11))
    ax.text(x,y+6800,"N",fontproperties=f["bold"],fontsize=12,color=INK,ha="center",va="bottom",zorder=12)
    x,y=491500,4514700
    for j in range(4):
        ax.add_patch(Rectangle((x+j*5000,y),5000,720,fc=INK if j%2==0 else "white",ec=INK,lw=.65,zorder=11))
    for j in (0,2,4):
        ax.text(x+j*5000,y-600,str(j*5)+(" km" if j==4 else ""),ha="center",va="top",color=INK,fontproperties=f["bold"],fontsize=9)
    ax.text(421000,4512000,"UTM 36N     /     km",color=MUTED,fontproperties=f["bold"],fontsize=9)


def plate_info(run,diag,g):
    s=run.summary;grid=s["grid"];m=grid["median"];n=s["n"]
    return [
      ("Land from orbit","The September image","9 SEP 2026","Sentinel-2A acquisition, UTC",
       "The forested ridges contrast with lighter settled valleys. One low-cloud pass keeps the observation date consistent across four tiles.",
       "B4, B3, B2   /   true colour","The 40 m working mosaic retains the same scene date across the province. The image source is recorded below."),
      ("Relief and access","Slope and connectivity",f"{g.area.area/1e6:,.1f} km²","Projected area of the province",
       "The public road network follows narrow valleys. The model measures straight-line distance to mapped features. It does not calculate driving time.",
       "Elevation above sea level, m","Copernicus GLO-30 represents surface heights in EGM2008. The working layer uses 80 m cells. Roads omit tertiary segments in this display only."),
      ("Where points fall","Spatial and temporal coverage",f"{diag['blocks']['occupied']} of {diag['blocks']['all']}","Blocks with at least one sample",
       "Counts are divided by the area of each block inside the boundary. An empty block has no observed training point and carries no evidence of low value.",
       "Points per km² within an 8 km block","Weeks begin on Monday. The first and last bins cover partial weeks. Counts describe sampling, not market activity."),
      ("Holding areas out","Spatial evaluation",f"{s['n_blocks']} blocks","Five outer folds with no shared block",
       "Each dot is tested once per model. Entire 8 km blocks stay together. Parameter selection uses three further spatial folds on the training side.",
       "Outer fold and test rows","Grey blocks have no training points. A held-out block can still be close to a training point across its boundary."),
      ("Estimated value","A common parcel profile",f"{m:,.0f} TL/m²","Median across the grid",
       f"{s['winner']} predicts a hypothetical 500 m² residential parcel with emsal 1.0, a 9.5 m limit and a single title. This reference does not certify building rights.",
       "Predicted asking price, TL/m²","The surface holds parcel characteristics fixed. Each 160 m cell represents one centre point. Roads and terrain vary from cell to cell."),
      ("Relative price","Land price index","100","Study-area median",
       "Divide each cell’s predicted rate by the median of all grid rates, then multiply by 100. Index 140 means 40% above the reference median.",
       "Index bands","The colour thresholds match the value plate. Every cell uses the same residential profile and the same province-wide reference."),
      ("Local associations","Cluster and outlier map",f"{s['moran']['I']:.3f}","Global Moran’s I for unit asking price",
       f"The global permutation p-value is {s['moran']['p']:.3f}. Local tests hold each point fixed and use 9,999 conditional draws of eight neighbours.",
       "Local Moran classification","The first term describes the point and the second its neighbours. The map applies a 5% false discovery rate correction across all local tests."),
      ("Limits of support","Where to check first",f"{grid['limited_pct']:.1f}%","Cells triggering one or more cautions",
       "A flagged cell lies beyond 5 km from training, exceeds a training range, uses filled elevation or contains a majority-water neighbourhood.",
       "Reference profile support","No flag is a screening result only. It cannot establish accuracy, land eligibility, a legal boundary or an independently appraised value.")
    ]


def graph(ax,keys,values,f,barcolor,heading):
    ax.set_facecolor("none")
    ax.set_title(heading,loc="left",fontproperties=f["bold"],fontsize=11,color=INK,pad=7)
    xx=np.arange(len(values))
    ax.bar(xx,values,color=barcolor,width=.66)
    for i,v in enumerate(values):
        ax.text(i,v+max(values)*.04,f"{v:,.0f}",ha="center",va="bottom",fontsize=9,color=INK,fontproperties=f["bold"])
    ax.set_xticks(xx,keys)
    for item in ax.get_xticklabels():
        item.set_fontproperties(f["sans"]);item.set_fontsize(8.4)
    ax.set_ylim(0,max(values)*1.32)
    ax.set_yticks([]);ax.tick_params(length=0,labelcolor=MUTED,pad=4)
    for spine in ax.spines.values():
        spine.set_visible(False)


def make_plate(i,f,g,run,blocks,diag,imgs):
    kind=NAMES[i]
    s=run.summary
    title,eyebrow,value,sub,body,key,note=plate_info(run,diag,g)[i]
    fig=plt.figure(figsize=(W,H),facecolor=PAPER)
    label(fig,f,.046,.968,"Parcel Atlas",23,INK,"serif")
    label(fig,f,.186,.961,"KARABÜK     /     TÜRKİYE                                        CME434   GEOGRAPHIC INFORMATION SYSTEMS",10,MUTED,"bold")
    label(fig,f,.955,.963,f"PLATE  {i+1:02d}   /   08",11,INK,"bold",ha="right")
    line(fig,.046,.924,.955,.924)
    width=.550
    ax=fig.add_axes([.066,.115,width,width*W/H])
    draw_map(ax,fig,f,g,run,blocks,kind,imgs)
    x=.650
    label(fig,f,x,.894,eyebrow.upper(),11,RUST,"bold")
    label(fig,f,x,.854,title,32,INK,"serif")
    label(fig,f,x,.804,textwrap.fill(body,54),12.8,MUTED,linespacing=1.36)
    line(fig,x,.670,.955,.670)
    label(fig,f,x,.641,value,29,INK,"serif")
    label(fig,f,x,.594,sub,11,MUTED)
    line(fig,x,.553,.955,.553)
    label(fig,f,x,.529,key,12.5,INK,"bold")
    def ramp(cols,txt):
        w=.298/len(cols)
        for j,c in enumerate(cols):
            rect(fig,x+j*w,.464,w+.0001,.022,c)
        for j,t in enumerate(txt):
            label(fig,f,x+(j+1)*w,.456,t,9.5,MUTED,"bold",ha="center")
    def keyrows(rows,step=.029):
        for j,(c,t,v) in enumerate(rows):
            yy=.485-step*j
            rect(fig,x,yy-.014,.011,.014,c)
            label(fig,f,x+.021,yy,t,11,INK)
            if v:
                label(fig,f,.945,yy,str(v),11,INK,"bold",ha="right")
    if kind=="rgb":
        keyrows([("#954230","Red","B04   /   10 m"),("#428354","Green","B03   /   10 m"),("#396da2","Blue","B02   /   10 m")])
    elif kind=="elevation":
        ramp(RELIEF,[str(k) for k in ELEV_CUTS])
        line(fig,x,.408,x+.023,.408,"#894325",2);label(fig,f,x+.03,.416,"Main road",10.5)
        line(fig,x+.151,.408,x+.174,.408,"#277cb1",2);label(fig,f,x+.181,.416,"River or canal",10.5)
    elif kind=="fold":
        folds=[r for r in s["folds"] if r["model"]==s["winner"]]
        keyrows([(FOLD[j],f"Fold {row['fold']}    /    {row['test_blocks']} blocks",f"{row['n_test']} points") for j,row in enumerate(folds)],.025)
        graph(fig.add_axes([x,.145,.285,.087]),[f"Fold {k+1}" for k in range(5)],[r["rmse"] for r in folds],f,FOLD,"Spatial RMSE  /  TL per m²")
    elif kind=="density":
        ramp(DENSITY,["0+","0.05","0.15","0.40"])
        label(fig,f,x,.417,"Grey indicates an empty block.",10.7,MUTED)
        weeks=diag["weeks"]
        graph(fig.add_axes([x,.145,.285,.087]),[a["week_start"][5:] for a in weeks],[a["n"] for a in weeks],f,"#307669","Weekly counts  /  month-day")
    elif kind in ("value","index"):
        med=s["grid"]["median"]
        ramp(COLORS,[f"{(k*med/100 if kind=='value' else k):,.0f}" for k in CUTS])
        label(fig,f,x,.417,f"{s['grid']['n']:,} cells     /     160 m     /     Konut",11,MUTED)
    elif kind=="lisa":
        keyrows([(LISA[k],label_,f"{s['lisa'].get(k,0)} points") for k,label_ in
                  [("HH","High–high"),("LL","Low–low"),("HL","High–low"),("LH","Low–high"),("NS","Not significant")]],.025)
    elif kind=="support":
        weak=s["grid"]["weak_n"]
        keyrows([(SUPPORT[0],"Within checks",f"{s['grid']['n']-weak:,} cells"),(SUPPORT[1],"Limited support",f"{weak:,} cells")])
    label(fig,f,x,.351 if kind in ("lisa","fold") else .37,textwrap.fill(note,58),11.6,MUTED,linespacing=1.45)
    if kind in ("density","fold"):
        locator(fig,f,g,[.142,.733,.153,.124])
        label(fig,f,.155,.725,"Karabük     /     EPSG:32636",9,INK,"bold")
    else:
        locator(fig,f,g,[x-.005,.134,.161,.124])
        label(fig,f,x+.174,.232,"Karabük Province",12,INK,"bold")
        label(fig,f,x+.174,.20,"WGS84 / UTM 36N\nEPSG:32636\nGrid north",10.8,MUTED,linespacing=1.35)
    line(fig,.046,.080,.955,.080)
    label(fig,f,.046,.065,f"{STUDENT}    /    Supervisor: {SUPERVISOR}    /    {s['created_utc'][:10]} UTC",9.5,INK,"bold")
    source="OSM outline and Copernicus GLO-30. © OpenStreetMap contributors, ODbL (openstreetmap.org/copyright). Natural Earth."
    if kind=="rgb":
        source+=" Modified Copernicus Sentinel data 2026 via "+g.sources["sentinel_source"]+"."
    elif kind in ("value","index","support","lisa","fold","density"):
        source+=" Modified Copernicus Sentinel data 2026. © ESA WorldCover 2021."
    label(fig,f,.046,.041,source,8.5,MUTED)
    flag="SIMULATED PRICES" if s["mode"]=="simulation" else "PRIVATE RESEARCH"
    label(fig,f,.954,.065,flag+"    /    "+s["version"],10,RUST,"bold",ha="right")
    label(fig,f,.954,.041,"Guidance only. No official appraisal.",9,INK,ha="right")
    return fig
def extra_charts(dest,f,run):
    s=run.summary
    fig,ax=plt.subplots(1,2,figsize=(11,4.7),facecolor=PAPER,gridspec_kw={"width_ratios":[1.0,1.18]})
    for a in ax:
        a.set_facecolor(PAPER)
        for side in ("right","top","left"):
            a.spines[side].set_visible(False)
        a.spines["bottom"].set_color(LINE);a.tick_params(length=0,labelcolor=MUTED,pad=7)
    df=run.listings
    ax[0].scatter(df.unit_tl_m2,df.oof_tl_m2,c=[FOLD[i-1] for i in df.fold],s=17,alpha=.78,edgecolors="white",linewidth=.3,zorder=4)
    hi=np.ceil(max(df.unit_tl_m2.max(),df.oof_tl_m2.max())/1000)*1000
    ax[0].plot([0,hi],[0,hi],ls="--",lw=1.2,color=RUST,zorder=3)
    ax[0].set_xlim(0,hi);ax[0].set_ylim(0,hi);ax[0].grid(color="#dce3da",lw=.6)
    ax[0].set_xlabel("Asking price (TL/m²)",fontproperties=f["bold"],color=INK,labelpad=8)
    ax[0].set_ylabel("Held-out estimate (TL/m²)",fontproperties=f["bold"],color=INK,labelpad=7)
    ax[0].set_title("Predictions by test fold",fontproperties=f["serif"],loc="left",color=INK,fontsize=19,pad=15)
    names=list(s["shap"])[:8][::-1]; vals=[s["shap"][k] for k in names]
    ax[1].barh(np.arange(len(vals)),vals,height=.58,color=["#80aa94"]*5+["#216859"]*3)
    ax[1].set_yticks(np.arange(len(vals)),[PRETTY[k] for k in names])
    ax[1].set_xticks([]);ax[1].spines["bottom"].set_visible(False)
    ax[1].set_xlim(0,max(vals)*1.18)
    for i,v in enumerate(vals):
        ax[1].text(v+max(vals)*.03,i,f"{v:,.0f}",va="center",fontproperties=f["bold"],color=INK)
    ax[1].set_title("Mean absolute SHAP",loc="left",fontproperties=f["serif"],color=INK,fontsize=19,pad=15)
    ax[1].set_xlabel("Contribution magnitude (TL/m²)",fontproperties=f["bold"],color=INK,labelpad=8)
    for a in ax:
        for t in a.get_xticklabels()+a.get_yticklabels():t.set_fontproperties(f["sans"])
    fig.subplots_adjust(wspace=.65,left=.095,right=.985,bottom=.17,top=.84)
    fig.savefig(dest/"explanation.png",dpi=195,facecolor=PAPER)
    plt.close(fig)


def make(g,run,destination):
    dest=Path(destination)
    dest.mkdir(parents=True,exist_ok=True)
    course=run.folder/"course"
    diag=json.loads((course/"diagnostics.json").read_text(encoding="utf8"))
    blocks=gpd.read_file(course/"report_blocks.gpkg")
    imgs=raster_images(g,run)
    # Matplotlib holds handles on Windows. Keep the three project-local font instances
    # as a documented cache instead of attempting to unlink them while they are open.
    font_cache=dest/".font-cache"
    font_cache.mkdir(exist_ok=True)
    f=fonts(font_cache)
    with PdfPages(dest/"Karabuk_Map_Atlas.pdf",metadata={"Title":"Karabük | Parcel Atlas","Author":STUDENT,"Subject":TITLE}) as pdf:
        for i,name in enumerate(NAMES):
            fig=make_plate(i,f,g,run,blocks,diag,imgs)
            pdf.savefig(fig,dpi=240,facecolor=PAPER)
            plt.close(fig)
            print("Plate",i+1,name,flush=True)
            fig=plt.figure(figsize=(8,8),facecolor="none")
            ax=fig.add_axes([0,0,1,1])
            draw_map(ax,fig,f,g,run,blocks,name,imgs,True)
            fig.savefig(dest/(name+".png"),dpi=180,transparent=True,bbox_inches="tight",pad_inches=.02)
            plt.close(fig)
    extra_charts(dest,f,run)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",type=Path,default=OUT/"simulation")
    p.add_argument("--layers",type=Path,default=LAYERS)
    p.add_argument("--dest",type=Path)
    ns=p.parse_args()
    geography=Geography(ns.layers)
    run=reopen(geography,ns.run)
    make(geography,run,ns.dest or ns.run/"figures")
