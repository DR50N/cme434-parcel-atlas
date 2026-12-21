"""Additional course exercises translated into decision diagnostics. No GPS traces or fire labels are used."""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import geopandas as gpd
from sklearn.model_selection import GroupKFold
from scipy.spatial import cKDTree
from shapely import box
import shapely as sh
from atlas.config import OUT, CRS, LABEL, SEED, LAYERS, BLOCK
from atlas.pipeline import reopen,write_json
from atlas.geo import Geography,block_ids
from atlas.model import estimator,fill,matrix,medians,metrics


def investigate(geo,run,destination):
    dest=Path(destination)
    dest.mkdir(parents=True,exist_ok=True)
    a=run.listings.copy()
    info={"mode":run.summary["mode"],"version":run.summary["version"]}
    t=pd.to_datetime(a.ilan_tarihi)
    a["week_start"]=(t-t.dt.dayofweek*pd.Timedelta("1D")).dt.strftime("%Y-%m-%d")
    a["weekly_group"]=a.week_start
    weekly=a.groupby("week_start").agg(n=("sample_id","size"),median_ask=(LABEL,"median"),
                                      min_date=("ilan_tarihi","min"),max_date=("ilan_tarihi","max")).reset_index()
    weekly.to_csv(dest/"listing_weeks.csv",index=False)
    info["weeks"]=weekly.to_dict("records")
    info["road_buffers"]={str(b):int((a.road_m<=b).sum()) for b in [100,250,500,600,1000]}
    info["proximity"]={"both_600m_road_2km_school":int(((a.road_m<=600)&(a.school_m<=2000)).sum()),
                       "area_over_1000m2":int((a.area_m2>1000).sum())}
    # Cross-check the stored distances with an independent spatial-index query on the full roads.
    main=geo.vectors[geo.vectors.kind=="road"].geometry.to_numpy()
    pts=sh.points(a.x.to_numpy(),a.y.to_numpy())
    trees=sh.STRtree(main)
    hit=trees.query(pts,predicate="dwithin",distance=600)[0]
    assert np.array_equal(np.unique(hit),np.flatnonzero(a.road_m.to_numpy()<=600))
    # A spatial join per complete or partially clipped 8 km reporting block.
    x0,y0,x1,y1=geo.area.bounds
    boxes=[]
    for x in np.arange(np.floor(x0/BLOCK)*BLOCK,x1,BLOCK):
        for y in np.arange(np.floor(y0/BLOCK)*BLOCK,y1,BLOCK):
            cell=geo.area.intersection(box(x,y,x+BLOCK,y+BLOCK))
            if cell.area>0:
                boxes.append(dict(block=int(block_ids(x,y,BLOCK)),geometry=cell))
    blocks=gpd.GeoDataFrame(boxes,crs=CRS)
    points=gpd.GeoDataFrame(a[["sample_id","fold","week_start",LABEL,"residual_tl_m2"]],crs=CRS,geometry=pts)
    bycell=points.sjoin(blocks,how="left",predicate="intersects")
    bycell=bycell.loc[bycell.block==bycell.index.map(a.block)].sort_index()
    if len(bycell)!=len(a) or not bycell.sample_id.is_unique:
        raise ValueError("Spatial join failed to retain one reporting block per location")
    grp=bycell.groupby("block").agg(n=("sample_id","size"),fold=("fold","first"),median_ask=(LABEL,"median"),
                                    mean_error=("residual_tl_m2","mean")).reset_index()
    joined=blocks.merge(grp,on="block",how="left")
    joined["n"]=joined.n.fillna(0).astype(int)
    joined["km2"]=joined.area/1e6
    joined["points_per_km2"]=joined.n/joined.km2
    joined["mode"]=run.summary["mode"]
    assert joined.n.sum()==len(a) and abs(joined.km2.sum()-geo.area.area/1e6)<.01
    joined.to_file(dest/"report_blocks.gpkg",layer="report_blocks",driver="GPKG")
    joined.drop(columns="geometry").to_csv(dest/"report_blocks.csv",index=False)
    bycell.groupby(["block","week_start"]).size().rename("n").reset_index().to_csv(dest/"space_time_counts.csv",index=False)
    info["blocks"]={"all":len(joined),"occupied":int((joined.n>0).sum()),"max_n":int(joined.n.max()),
                    "occupied_km2":float(joined.loc[joined.n>0,"km2"].sum()),"area_km2":float(joined.km2.sum())}
    # Preserve each listing profile. Displace projected coordinates on eight bearings.
    # This is a sensitivity test. The radii are scenarios, not assertions of GNSS precision.
    jitter=[];info["position"]={}
    for radius in (10,30,100):
        angles=np.arange(8)*np.pi/4
        x=(a.x.to_numpy()[:,None]+radius*np.cos(angles)).ravel()
        y=(a.y.to_numpy()[:,None]+radius*np.sin(angles)).ravel()
        valid=geo.contains(x,y)
        orig=a.iloc[np.arange(len(a)).repeat(8)[valid]].reset_index(drop=True)
        delta=geo.spatial(x[valid],y[valid])
        relocated=orig.assign(**{key:delta[key] for key in delta})
        pred=run.model.predict(relocated)
        dif=100*(pred/orig.fitted_tl_m2-1)
        jitter.append(pd.DataFrame(dict(sample_id=orig.sample_id,radius_m=radius,change_pct=dif,
                                         bearing_from_east_deg=np.tile(np.arange(8)*45,len(a))[valid])))
        info["position"][str(radius)]={"attempts":int(len(x)),"used":int(valid.sum()),"outside":int((~valid).sum()),
                   "median_abs_pct":float(np.median(np.abs(dif))),"p95_abs_pct":float(np.quantile(np.abs(dif),.95)),
                   "max_abs_pct":float(np.max(np.abs(dif)))}
    pd.concat(jitter).to_csv(dest/"position_sensitivity.csv",index=False)
    # Robustness check only. Hyperparameters frozen from the primary analysis, not an independent test.
    x=matrix(a)
    y=a[LABEL].to_numpy()
    info["fixed_specification"]={}
    for side in (4000,8000,12000):
        groups=block_ids(a.x,a.y,side)
        if len(set(groups))<5:
            continue
        pred=np.full(len(y),np.nan)
        for tr,te in GroupKFold(5).split(x,y,groups):
            m=medians(x[tr])
            selected=estimator(run.model.name,run.summary["parameters"]).fit(fill(x[tr],m),y[tr])
            from atlas.model import predict
            pred[te]=np.maximum(1,predict(selected,fill(x[te],m)))
        info["fixed_specification"][str(side)]={"blocks":len(set(groups)),**metrics(y,pred)}
    info["rank_stability"]={"top10_all_trials_90pct":int((a.rank_hi<=10).sum()),
                           "median_rank_width":float(np.median(a.rank_hi-a.rank_lo))}
    a[["sample_id","preference","rank_lo","rank_hi","gap_pct","road_m","slope_deg"]].sort_values("preference",ascending=False).to_csv(dest/"preference_sensitivity.csv",index=False)
    write_json(dest/"diagnostics.json",info)
    print(json_preview(info))
    return info


def json_preview(info):
    return {k:v for k,v in info.items() if k!="weeks"}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",type=Path,default=OUT/"simulation")
    p.add_argument("--layers",type=Path,default=LAYERS)
    args=p.parse_args()
    geo=Geography(args.layers)
    investigate(geo,reopen(geo,args.run),args.run/"course")
