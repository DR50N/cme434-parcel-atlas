"""The price check, its held-out counterpart and the fixed-profile surface use separate references."""
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from .config import DEFAULT_PROFILE, FEATURES, SPATIAL, PRETTY, LABEL
from .intake import number, profile, coordinates, Invalid


def verdict(gap):
    return np.where(np.asarray(gap)<-15-1e-9,"Underpriced",
                    np.where(np.asarray(gap)>15+1e-9,"Overpriced","Fair"))


def surface(geo,model,df,zone=None):
    reference=DEFAULT_PROFILE.copy()
    if zone:
        reference["imar_durumu"]=zone
    a=geo.grid.assign(**reference)
    values=model.predict(a)
    if not np.isfinite(values).all() or np.ptp(values)<.001:
        raise ValueError("Refusing to publish a flat or non-finite prediction grid.")
    median=float(np.median(values))
    distance=cKDTree(df[["x","y"]]).query(a[["x","y"]])[0]
    unseen=model.flags(a)
    weak=((distance>5000)|(unseen>0)|(a.dem_edge.to_numpy()>0)|(a.water_share.to_numpy()>.5))
    return {"unit":values, "index":values*100/median,"median":median,
            "nearest_m":distance,"flags":unseen,"weak":weak,"profile":reference}


def layer_values(geo,vals,missing=np.nan):
    out=np.full(geo.shape,missing,dtype=np.float32)
    out[geo.mask]=vals
    return out


def position_test(geo,model,loc,params,base,price,corrected=False):
    """Move the pin on eight UTM bearings. This is a sensitivity range, never a confidence interval."""
    radii=np.repeat([10,30,100],8)
    angles=np.tile(np.arange(8)*np.pi/4,3)
    x=loc["x"]+radii*np.sin(angles)
    y=loc["y"]+radii*np.cos(angles)
    inside=geo.contains(x,y)
    shifted=np.full(len(radii),np.nan)
    if inside.any():
        inputs=geo.spatial(x[inside],y[inside]).assign(**params)
        shifted[inside]=model.predict(inputs)
    centre=str(verdict(100*(price/(params["area_m2"]*base)-1))) if price else None
    rings=[]
    for radius in (10,30,100):
        mask=(radii==radius)&inside
        rates=shifted[mask]
        ring={"radius_m":radius,"used":int(mask.sum()),"outside":8-int(mask.sum())}
        if len(rates):
            ring.update(low=float(rates.min()),high=float(rates.max()),
                        max_change_pct=float(100*np.max(np.abs(rates/base-1))))
            if centre:
                checks=verdict(100*(price/(params["area_m2"]*rates)-1))
                ring["changed"]=int(np.count_nonzero(checks!=centre))
        rings.append(ring)
    return {"rings":rings,"corrected_centre":bool(corrected)}


def compare_site(geo,model,data,row,explain=True):
    params=profile(row)
    lon,lat=coordinates(row)
    try:
        loc=geo.locate(lon,lat)
    except ValueError as exc:
        raise Invalid(str(exc)) from None
    closest,j=cKDTree(data[["x","y"]]).query([loc["x"],loc["y"]])
    # Honour an uploaded point survey at its matched parcel, never paint it on unrelated cells.
    corrected=closest<=.5 and data.iloc[j].feature_source!="local"
    if corrected:
        loc.update({k:float(data.iloc[j][k]) for k in SPATIAL})
    query=pd.DataFrame([{**loc,**params}])
    rates=model.predict(query)
    base=float(rates[0])
    price=number(row.get("fiyat_tl"),"Asking price (TL)",1,1e12) if row.get("fiyat_tl") not in (None,"") else None
    gap=(price/(params["area_m2"]*base)-1)*100 if price else None
    flags=[]
    if closest>5000:
        flags.append("Nearest training point is over 5 km away.")
    if loc["dem_edge"]:
        flags.append("Terrain near this boundary uses a filled elevation cell.")
    if loc["water_share"]>.5:
        flags.append("Water dominates this neighbourhood. Check land eligibility.")
    if loc["tree_share"]>.8:
        flags.append("High tree cover. Confirm development rights separately.")
    for key,levels in model.levels.items():
        if params[key] not in levels:
            flags.append(f"{PRETTY[key]} was unseen in training.")
    outside=[PRETTY[k] for k,(lo,hi) in model.ranges.items() if not lo<=query.iloc[0][k]<=hi]
    if outside:
        flags.append("Beyond training range — "+", ".join(outside)+".")
    result=dict(unit=base,total=base*params["area_m2"],gap_pct=gap,
                verdict=str(verdict(gap)) if gap is not None else None,
                nearest_m=float(closest),flags=flags,inputs=params,location=loc)
    if explain:
        result["position"]=position_test(geo,model,loc,params,base,price,corrected)
        sh=model.explain(query).iloc[0]
        result["raw_unit"]=float(sh.raw_tl_m2)
        if result["raw_unit"]<1:
            flags.append("A 1 TL/m² floor applies. Contributions describe the raw prediction before this adjustment.")
        result["base"]=float(sh.base_tl_m2)
        result["effects"]=[{"name":PRETTY[k],"tl":float(sh[k])} for k in sh[FEATURES].abs().sort_values(ascending=False).index]
    if row.get("new_emsal") not in (None,""):
        emsal=number(row["new_emsal"],"Scenario emsal",0,20)
        alt=float(model.predict(query.assign(emsal=emsal))[0])
        lo,hi=model.ranges.get("emsal",(None,None))
        result["scenario"]=dict(emsal=emsal,unit=alt,delta=alt-base,delta_pct=100*(alt/base-1),
                                outside=bool(lo is None or emsal<lo or emsal>hi))
    return result
