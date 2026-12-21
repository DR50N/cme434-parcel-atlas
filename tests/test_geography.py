"""Independent checks on point-in-polygon, proximity, folds and explanatory outputs."""
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
import rasterio
from shapely import Point
from atlas.config import ACCESS, ATTRS, BLOCK, CRS, FEATURES, GRID, LABEL, OUT, RASTER, SPATIAL
from atlas.geo import TO_LL,block_ids
from atlas.model import CANDIDATES, NUMERIC, fill, matrix, medians, folds_for
from atlas.spatial import global_moran, local_moran, benjamini_hochberg
from atlas.valuation import compare_site, surface, verdict
from tools.make_demo import demo


def test_geo_contract(geo,run):
    assert geo.area.is_valid and geo.area.area/1e6==pytest.approx(4035.507989,abs=.001)
    assert geo.data.shape==(11,1100,1125) and geo.affine.a==80
    assert 0 not in geo.vectors.is_valid.values
    assert geo.vectors.groupby("kind").size().to_dict()==geo.sources["osm_features"]
    assert len(geo.vectors)==6000
    assert geo.sources["dem_nearest_filled_cells"]==0
    assert len(FEATURES)==len(set(FEATURES))==25
    assert set(FEATURES)==set(ATTRS+list(RASTER)+list(ACCESS))
    assert not set(FEATURES).intersection(["ilan_no","url","fiyat_tl",LABEL,"gap_pct","fold","sample_id","x","y"])
    assert geo.hash==run.summary["geo_hash"]


def test_deterministic_simulation(geo,run):
    generated=demo(geo).iloc[:420]
    assert run.summary["mode"]=="simulation"
    assert run.summary["collection_period"] is None
    pd.testing.assert_frame_equal(run.data[generated.columns],generated,check_dtype=False,rtol=1e-12)
    assert np.allclose(run.data[LABEL],run.data.fiyat_tl/run.data.area_m2)
    assert run.listings.sample_id.is_unique and len(run.listings)==420
    assert not {"url","ilan_no","kimden","phone"}.intersection(run.data.columns)


def test_coordinates_and_independent_distances(geo,run):
    q=run.data.iloc[309]
    x,y=geo.project(q.longitude,q.latitude)
    assert (float(x),float(y))==pytest.approx((472432.190,4569793.197),abs=.002)
    assert TO_LL.transform(float(x),float(y))==pytest.approx((q.longitude,q.latitude),abs=1e-8)
    assert geo.contains(x,y)
    point=Point(x,y)
    for field,kind in ACCESS.items():
        vectors=geo.vectors
        subset=vectors[vectors.place=="Karabük"] if kind=="centre" else vectors[vectors.kind==kind]
        direct=min(g.distance(point) for g in subset.geometry)
        assert direct==pytest.approx(q[field],abs=.000001)
    with pytest.raises(ValueError,match="outside"):
        geo.locate(41.19,32.62)


def test_cached_features_against_fresh_samples(geo):
    cells=geo.grid.iloc[::809]
    assert len(geo.grid)==geo.mask.sum()==157631 and geo.transform.a==GRID==160
    fresh=geo.spatial(cells.x,cells.y)
    assert np.allclose(cells[SPATIAL],fresh[SPATIAL],rtol=0,atol=1e-8)
    assert np.array_equal(cells.dem_edge,fresh.dem_edge)
    assert np.all(geo.contains(geo.grid.x.to_numpy(),geo.grid.y.to_numpy()))
    assert np.isfinite(geo.grid[SPATIAL]).all().all()
    assert (geo.grid[["built_share","tree_share","water_share"]].sum(axis=1)<=1.0002).all()


@pytest.mark.parametrize("ext,epsg",[("gpkg",32636),("shp",32636),("geojson",4326)])
def test_point_exports(run,ext,epsg):
    table=gpd.read_file(run.folder/("value_points."+ext))
    assert table.crs.to_epsg()==epsg and table.geom_type.eq("Point").all()
    assert len(table)==len(run.listings)
    if ext=="shp":
        aliases=json.loads((run.folder/"shapefile_fields.json").read_bytes())
        assert all(len(x)<=10 for x in aliases.values())
        table=table.rename(columns={v:k for k,v in aliases.items()})
    assert set(table.columns)==set(run.listings.columns)|{"geometry"}
    table=table.to_crs(CRS)
    assert np.hypot(table.geometry.x-run.data.x,table.geometry.y-run.data.y).max()<.002
    for f in ["sample_id","imar_durumu","tapu_durumu","verdict","lisa","data_mode"]:
        assert table[f].tolist()==run.listings[f].tolist()
    assert np.allclose(table[SPATIAL+[LABEL]],run.data[SPATIAL+[LABEL]],atol=1e-6)


def test_outputs_and_flags(geo,run):
    df=pd.read_csv(run.folder/"regression_dataset.csv")
    assert list(df.columns)==["sample_id","latitude","longitude","x","y",LABEL]+FEATURES
    assert np.allclose(df[LABEL],run.listings[LABEL])
    for f,count in [("valuation",5),("price_index",1)]:
        with rasterio.open(run.folder/(f+".tif")) as src:
            assert src.count==count and src.crs.to_epsg()==CRS and src.transform==geo.transform
            assert src.nodata==-9999 and src.tags()["data_mode"]=="simulation"
            a=src.read()
            assert np.all(a[:,~geo.mask]==-9999)
            assert np.isfinite(a[:,geo.mask]).all()
            assert np.median(a[1 if count==5 else 0,geo.mask])==pytest.approx(100,abs=1e-5)
            assert np.allclose(a[1 if count==5 else 0,geo.mask],run.grid["index"])
    assert int(run.grid["weak"].sum())==103695
    assert np.array_equal(run.grid["weak"],(run.grid["nearest_m"]>5000)|
        (run.grid["flags"]>0)|(geo.grid.dem_edge.to_numpy()>0)|(geo.grid.water_share.to_numpy()>.5))
    assert np.allclose(run.grid["unit"]*100/run.grid["median"],run.grid["index"],atol=.0001)


def test_reprediction(geo,run):
    reproduced=surface(geo,run.model,run.data)
    for field in ["unit","index","nearest_m","flags","weak"]:
        assert np.allclose(reproduced[field],run.grid[field],rtol=1e-6)
    assert reproduced["median"]==pytest.approx(run.grid["median"],rel=1e-8)
    another=surface(geo,run.model,run.data,"Ticaret")
    assert np.median(another["index"])==pytest.approx(100)
    assert not np.allclose(another["unit"],reproduced["unit"])


def test_disjoint_folds_and_scores(run):
    p=pd.read_csv(run.folder/"out_of_fold.csv")
    metrics=pd.read_csv(run.folder/"model_comparison.csv").set_index("model")
    assert p.sample_id.tolist()==run.listings.sample_id.tolist()
    assert p.fold.value_counts().to_dict()==dict.fromkeys(range(1,6),84)
    assert p.block.nunique()==49 and p.groupby("block").fold.nunique().max()==1
    assert np.array_equal(p.block,block_ids(run.listings.x,run.listings.y,BLOCK))
    y=run.data[LABEL].to_numpy()
    for k in metrics.index:
        err=y-p[k].to_numpy()
        assert np.sqrt((err**2).mean())==pytest.approx(metrics.loc[k,"rmse"],abs=1e-6)
        assert np.abs(err).mean()==pytest.approx(metrics.loc[k,"mae"])
        assert 1-err@err/np.sum((y-y.mean())**2)==pytest.approx(metrics.loc[k,"r2"])
    assert metrics.loc[list(CANDIDATES)].rmse.idxmin()==run.model.name=="XGBoost"
    assert np.allclose(run.listings.oof_tl_m2,p[run.model.name])
    assert np.allclose(run.listings.residual_tl_m2,y-p[run.model.name])
    assert np.allclose(run.listings.gap_pct,100*(y/p[run.model.name]-1))
    for k in range(1,6):
        assert np.allclose(p.loc[p.fold==k,"Training mean"],y[p.fold!=k].mean())


def test_nested_tuning_trace(run):
    history=pd.read_csv(run.folder/"tuning.csv")
    folds=pd.read_csv(run.folder/"fold_scores.csv")
    assert len(history)==54 and len(folds)==25
    assert history.groupby(["partition","model"]).candidate.nunique().eq(3).all()
    assert (folds.shared_blocks==0).all()
    x=matrix(run.data)
    assert x.shape==(420,38)
    y=run.data[LABEL].to_numpy()
    groups=run.listings.block.to_numpy()
    for i,(tr,te,_,__) in enumerate(folds_for(x,y,groups,np.arange(len(x)),5),1):
        assert not (set(groups[tr])&set(groups[te]))
        for tri,vai,_,__ in folds_for(x,y,groups,tr,3):
            assert not (set(groups[tri])&set(groups[vai]))
            assert not (set(tri)|set(vai))&set(te)
        trace=history[history.partition=="outer_"+str(i)]
        scored=folds[folds.fold==i]
        assert scored.inner_winner.eq(trace.loc[trace.rmse.idxmin(),"model"]).all()
        for model,sub in trace.groupby("model"):
            assert sub.loc[sub.rmse.idxmin(),"candidate"]==scored.loc[scored.model==model,"candidate"].item()


def test_missingness(run):
    sample=run.data.iloc[:8].copy()
    sample["emsal"]=np.nan
    sample.loc[0,"gabari_m"]=np.nan
    x=matrix(sample)
    m=medians(x)
    assert m[1]==0 and m[2]==np.median(sample.gabari_m[1:])
    assert np.all(x[:,len(NUMERIC)]==1) and x[:,len(NUMERIC)+1].sum()==1
    assert np.isfinite(fill(x,m)).all()


def test_shap_export(run):
    sh=pd.read_csv(run.folder/"shap_values.csv")
    error=np.abs(sh[FEATURES].sum(axis=1)+sh.base_tl_m2-run.listings.fitted_tl_m2)
    assert error.max()<.02
    assert error.max()==pytest.approx(run.summary["shap_max_error"],abs=.00001)
    assert np.allclose(sh[FEATURES].abs().mean(),[run.summary["shap"][x] for x in FEATURES])
    assert run.model.explain(run.data.iloc[:8])[FEATURES].shape==(8,25)


def test_moran_independent(run):
    df=run.listings
    xy=df[["x","y"]].to_numpy()
    d=np.sqrt(((xy[:,None,:]-xy[None,:,:])**2).sum(axis=2))
    nbr=np.argsort(d,axis=1)[:,1:9]
    v=df[LABEL].to_numpy()
    z=(v-v.mean())/v.std()
    local=z*z[nbr].mean(axis=1)
    assert np.allclose(local,df.local_i)
    assert local.mean()==pytest.approx(run.summary["moran"]["I"])
    assert global_moran(v,xy)==run.summary["moran"]
    corrected=local_moran(v,xy)
    assert np.allclose(corrected.local_q,df.local_q)
    assert corrected.lisa.value_counts().to_dict()=={"NS":385,"HH":34,"LH":1}
    assert np.array_equal(df.lisa!="NS",df.local_q<=.05)
    assert np.allclose(benjamini_hochberg([.01,.04,.03,.002]),[.02,.04,.04,.008])
    with pytest.raises(ValueError,match="nonconstant"):
        global_moran(np.ones(420),xy)


def test_course_joins_and_sensitivity(run):
    root=run.folder/"course"
    polygons=gpd.read_file(root/"report_blocks.gpkg")
    assert len(polygons)==93 and polygons.n.sum()==420 and (polygons.n>0).sum()==49
    assert np.isclose(polygons.area.sum()/1e6,4035.507989)
    assert np.allclose(polygons.n/polygons.km2,polygons.points_per_km2)
    weeks=pd.read_csv(root/"listing_weeks.csv")
    counts=pd.read_csv(root/"space_time_counts.csv")
    assert weeks.n.sum()==counts.n.sum()==420
    assert counts.groupby("week_start").n.sum().to_dict()==dict(zip(weeks.week_start,weeks.n))
    assert (run.data.road_m<=600).sum()==356
    assert ((run.data.road_m<=600)&(run.data.school_m<=2000)).sum()==118
    assert (run.listings.rank_hi<=10).sum()==7
    d=pd.read_csv(root/"position_sensitivity.csv")
    assert len(d)==420*8*3-1
    assert np.quantile(np.abs(d[d.radius_m==100].change_pct),.95)==pytest.approx(18.3044959)
    assert d.groupby("radius_m").size().to_dict()=={10:3360,30:3360,100:3359}


def test_quote_matches_worked_example(geo,run):
    parcel=run.data.iloc[309].to_dict()
    parcel["new_emsal"]=2
    r=compare_site(geo,run.model,run.data,parcel)
    assert r["verdict"]=="Fair"
    assert r["unit"]==pytest.approx(2307.89209,abs=.02)
    assert r["scenario"]["delta_pct"]==pytest.approx(35.62505,abs=.01)
    assert abs(r["base"]+sum(x["tl"] for x in r["effects"])-r["unit"])<.02
    assert [k["changed"] for k in r["position"]["rings"]]==[0,0,0]
    assert list(verdict([-15.001,-15,0,15,15.001]))==["Underpriced","Fair","Fair","Fair","Overpriced"]

def test_buffered_outer_gaps(run):
    from scipy.spatial import cKDTree
    a=run.listings
    pts=a[["x","y"]].to_numpy()
    f=run.folder/"course"
    info=json.loads((f/"buffered_check.json").read_bytes())
    assert info["input_digest"]==run.summary["input_digest"] and info["radius_m"]==1000
    pred=pd.read_csv(f/"buffered_predictions.csv")
    assert np.array_equal(pred.fold,a.fold) and np.array_equal(pred.sample_id,a.sample_id)
    tune=pd.read_csv(f/"buffered_tuning.csv")
    assert len(tune)==5*3*3
    for fold in info["folds"]:
        test=a.fold==fold["fold"]
        d=cKDTree(pts[test]).query(pts[~test])[0]
        assert np.sum(d<=1000)==fold["removed"]
        assert np.min(d[d>1000])==pytest.approx(fold["min_distance_m"])
        assert np.allclose(pred.loc[test,fold["inner_winner"]],pred.loc[test,"Nested selection"])
    for family,score in info["scores"].items():
        assert np.sqrt(np.mean((a[LABEL]-pred[family])**2))==pytest.approx(score["rmse"])
    assert min(CANDIDATES,key=lambda name:info["scores"][name]["rmse"])=="XGBoost"
