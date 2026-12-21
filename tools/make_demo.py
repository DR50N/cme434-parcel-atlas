"""Generate fabricated prices and parcel attributes for engineering QA only.

Locations are sampled from the province, never copied from online ads. No seller,
ad number or listing URL is invented. The formula is public to make the limits
of model validation with generated labels explicit.
"""
import json
import numpy as np
import pandas as pd
from atlas.geo import Geography, TO_LL
from atlas.config import DEMO, SEED, PUBLIC, SPATIAL, FEATURE_UPLOAD
from atlas.intake import clean_listings


def as_geojson(df, path):
    records=[]
    for obj in df.to_dict("records"):
        geom={"type":"Point","coordinates":[obj.pop("longitude"),obj.pop("latitude")]}
        records.append(dict(type="Feature",geometry=geom,properties=obj))
    path.write_text(json.dumps({"type":"FeatureCollection","features":records},ensure_ascii=False,indent=2),encoding="utf8")


def demo(geo,n=432):
    rng=np.random.default_rng(SEED)
    pool=geo.grid
    # Sampling favours connected low-slope areas but keeps a rural stratum for QA.
    keep=(pool.slope_deg<22)&(pool.water_share<.1)&(pool.tree_share<.8)&(pool.dem_edge==0)
    pool=pool.loc[keep].reset_index(drop=True)
    w=(np.exp(-pool.town_m/3500)+0.015)*(.15+np.exp(-pool.road_m/900))
    sample=pool.iloc[rng.choice(len(pool),n,p=np.asarray(w/w.sum()),replace=False)]
    x=sample.x.to_numpy()+rng.uniform(-55,55,n)
    y=sample.y.to_numpy()+rng.uniform(-55,55,n)
    outside=~geo.contains(x,y)
    x[outside]=sample.x.to_numpy()[outside]
    y[outside]=sample.y.to_numpy()[outside]
    lon,lat=TO_LL.transform(x,y)
    lon=np.round(lon,7)
    lat=np.round(lat,7)
    sp=geo.spatial(*geo.project(lon,lat))
    zone=rng.choice(["Konut","Ticaret","Sanayi","Turizm"],size=n,p=[.64,.17,.13,.06])
    area=np.clip(np.round(rng.lognormal(6.48,.76,n)),145,4900)
    deed=rng.choice(["Müstakil","Hisseli"],size=n,p=[.81,.19])
    emsal=rng.choice([.3,.5,.8,1.,1.2,1.5,2.,2.5],n)
    gabari=rng.choice([6.5,9.5,12.5,15.5,18.5],n)
    effect=pd.Series(zone).map({"Konut":1.,"Ticaret":1.32,"Sanayi":.8,"Turizm":1.12}).to_numpy()
    base=(620+1550*np.exp(-sp.town_m/5500)+1900*np.exp(-sp.centre_m/9600)
          +1150*np.exp(-sp.road_m/600)+730*sp.built_share+175*np.exp(-sp.school_m/1550))
    # Deliberately include an unobserved spatial term and price noise. These are arbitrary parameters.
    rate=(base*effect*(area/500)**(-.21)*(.74+.26*emsal)*(.91+.008*gabari)
          *np.where(deed=="Hisseli",.79,1.)*np.exp(-.012*sp.slope_deg)
          *np.exp(.085*np.cos(x/7200)+.075*np.sin(y/5400)+rng.normal(0,.16,n)))
    price=np.round(rate*area/1000)*1000
    dates=pd.to_datetime("2026-10-15")+pd.to_timedelta(rng.integers(0,52,n),unit="D")
    df=pd.DataFrame(dict(ilan_tarihi=dates.strftime("%Y-%m-%d"),longitude=lon,latitude=lat,
                        imar_durumu=zone,area_m2=area,fiyat_tl=price,emsal=emsal,gabari_m=gabari,
                        tapu_durumu=deed))[PUBLIC]
    return df


if __name__=="__main__":
    DEMO.mkdir(parents=True, exist_ok=True)
    if any(DEMO.glob("*simulated*")):
        raise FileExistsError("Use a fresh checkout for a new simulation.")
    geo=Geography()
    example=demo(geo)
    base=example.iloc[:420]
    extra=example.iloc[420:]
    base.to_csv(DEMO/"simulated_listings.csv",index=False)
    extra.to_csv(DEMO/"add_12_simulated.csv",index=False)
    as_geojson(extra,DEMO/"add_12_simulated.geojson")
    f=clean_listings(base.iloc[:3].to_dict("records"),geo)
    f["observed_on"]="2026-12-10"
    f["method"]="simulation"
    # Simulate a follow-up transport survey at existing locations for the upload test.
    f["transit_m"]=(.72*f["transit_m"]).round(2)
    fixed=f[FEATURE_UPLOAD].round(7)
    fixed.to_csv(DEMO/"revise_3_simulated.csv",index=False)
    as_geojson(fixed,DEMO/"revise_3_simulated.geojson")
    print(f"Generated {len(base)} explicitly synthetic labels and {len(extra)} test additions")
