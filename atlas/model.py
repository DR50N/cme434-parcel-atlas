"""Nested spatial evaluation, regression, SHAP and valuation.
Tuning, missing-value medians and the intercept baseline are all fitted on training rows only.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold
from sklearn.metrics import mean_squared_error, r2_score, mean_absolute_error
from lightgbm import LGBMRegressor
from xgboost import XGBRegressor

from .config import (FEATURES, SPATIAL, LABEL, BLOCK, DEEDS, ZONES, SEED)
from .geo import block_ids
from .intake import Invalid

NUMERIC = ["area_m2","emsal","gabari_m"] + SPATIAL
CATEGORIES = {"imar_durumu": ZONES, "tapu_durumu":DEEDS}
GROUPS = NUMERIC + ["emsal","gabari_m"] + [k for k,levels in CATEGORIES.items() for _ in levels]
CANDIDATES = {
    "Random Forest":[dict(n_estimators=85,min_samples_leaf=2,max_features=.70),
                     dict(n_estimators=120,min_samples_leaf=4,max_features=1.),
                     dict(n_estimators=110,min_samples_leaf=1,max_features=.9)],
    "XGBoost":[dict(n_estimators=120,max_depth=3,learning_rate=.075,min_child_weight=3),
               dict(n_estimators=140,max_depth=4,learning_rate=.055,min_child_weight=4),
               dict(n_estimators=175,max_depth=2,learning_rate=.08,min_child_weight=2)],
    "LightGBM":[dict(n_estimators=110,num_leaves=10,learning_rate=.075,min_child_samples=8),
                dict(n_estimators=125,num_leaves=18,learning_rate=.055,min_child_samples=12),
                dict(n_estimators=160,num_leaves=7,learning_rate=.06,min_child_samples=6)],
}


class LogRidge:
    """Log target, logarithmic distance and area, training-only scaling."""
    def __init__(self, alpha):
        from sklearn.linear_model import Ridge
        from sklearn.preprocessing import StandardScaler
        self.scale = StandardScaler()
        self.reg = Ridge(alpha=alpha)

    @staticmethod
    def transform(x):
        from .config import ACCESS
        z = x.astype(float, copy=True)
        cols = [NUMERIC.index(k) for k in ["area_m2", *ACCESS]]
        z[:, cols] = np.log1p(z[:, cols])
        return z

    def fit(self, x, y):
        self.reg.fit(self.scale.fit_transform(self.transform(x)), np.log1p(y))
        return self

    def predict(self, x):
        return np.expm1(self.reg.predict(self.scale.transform(self.transform(x))))

    def explain(self, x):
        # Fixed reference = training mean of each transformed column. A coalition
        # has value exp(intercept) * product(exp(delta_i)) - 1. Integrating
        # inclusion probability from 0 to 1 gives each Shapley marginal exactly.
        z = self.scale.transform(self.transform(x)) * self.reg.coef_
        groups = np.asarray(GROUPS)
        delta = np.column_stack([z[:, groups == k].sum(axis=1) for k in FEATURES])
        change = np.expm1(delta)
        nodes, weights = np.polynomial.legendre.leggauss((len(FEATURES)+1)//2)
        phi = np.zeros_like(change)
        for t, w in zip((nodes+1)/2, weights/2):
            factors = 1 + t*change
            phi += w * change * factors.prod(axis=1, keepdims=True) / factors
        phi *= np.exp(self.reg.intercept_)
        result = pd.DataFrame(phi, columns=FEATURES)
        result["base_tl_m2"] = np.expm1(self.reg.intercept_)
        result["raw_tl_m2"] = self.predict(x)
        if not np.allclose(result[FEATURES].sum(axis=1)+result.base_tl_m2, result.raw_tl_m2):
            raise RuntimeError("Log Ridge contributions failed reconstruction")
        return result


def estimator(name,h):
    if name == "Log Ridge":
        return LogRidge(**h)
    opts = dict(random_state=SEED,n_jobs=1,**h)
    if name == "Random Forest":
        return RandomForestRegressor(**opts)
    if name == "LightGBM":
        return LGBMRegressor(verbosity=-1,force_col_wise=True,deterministic=True,**opts)
    if name == "XGBoost":
        return XGBRegressor(tree_method="hist",objective="reg:squarederror",**opts)
    raise ValueError("Unknown model")


def matrix(df):
    a=df[NUMERIC].to_numpy(dtype=np.float32)
    inc=[a, np.isnan(a[:,1:3]).astype(np.float32)]
    for col,levels in CATEGORIES.items():
        if not df[col].isin(levels).all():
            raise Invalid(f"Unknown category in {col}.")
        inc.append((df[col].to_numpy()[:,None]==np.array(levels)[None,:]).astype(np.float32))
    return np.hstack(inc)


def medians(a):
    # The two planning fields are optional. Zero is a computational fallback only
    # when an entire training partition lacks the field. Missing flags remain active.
    return np.array([np.median(c[np.isfinite(c)]) if np.isfinite(c).any() else 0. for c in a.T],dtype="float32")


def fill(a,m):
    return np.where(np.isfinite(a),a,m)


def metrics(y,p):
    return {"r2":float(r2_score(y,p)) if len(y)>1 and np.std(y)>0 else None,
            "rmse":float(np.sqrt(mean_squared_error(y,p))),"mae":float(mean_absolute_error(y,p))}


def predict(model,x):
    if isinstance(model,LGBMRegressor):
        return model.booster_.predict(x,num_threads=1)
    return model.predict(x).astype(float)


def folds_for(a,y,groups,indices,n_splits):
    cv=GroupKFold(n_splits=n_splits)
    for it,iv in cv.split(indices,y[indices],groups[indices]):
        tr,va=indices[it],indices[iv]
        if np.intersect1d(groups[tr],groups[va]).size:
            raise RuntimeError("Spatial block leakage")
        m=medians(a[tr])
        yield tr,va,fill(a[tr],m),fill(a[va],m)


def tuned(a,y,groups,indices,n_splits,trace,stage,candidates=CANDIDATES):
    splits=list(folds_for(a,y,groups,indices,n_splits))
    results={}
    for name,params in candidates.items():
        rmses=[]
        for num,h in enumerate(params,1):
            err=[]
            for tr,va,xa,xb in splits:
                model=estimator(name,h).fit(xa,y[tr])
                err.extend((predict(model,xb)-y[va])**2)
            rmse=float(np.sqrt(np.mean(err)))
            rmses.append(rmse)
            trace.append({"partition":stage,"model":name,"candidate":num,"rmse":rmse,**h})
        results[name]=(params[int(np.argmin(rmses))],min(rmses))
    return results


@dataclass
class Predictor:
    name:str
    model:object
    missing:np.ndarray
    levels:dict
    ranges:dict

    def predict(self,df):
        result=predict(self.model,fill(matrix(df),self.missing))
        if not np.isfinite(result).all():
            raise ValueError("Prediction has missing or infinite results")
        return np.maximum(result,1.)

    def explain(self,df):
        x=fill(matrix(df),self.missing)
        if self.name=="Log Ridge":
            return self.model.explain(x)
        if self.name=="LightGBM":
            raw=self.model.booster_.predict(x,pred_contrib=True,num_threads=1)
            base,phi=raw[:,-1],raw[:,:-1]
        elif self.name=="XGBoost":
            from xgboost import DMatrix
            raw=self.model.get_booster().predict(DMatrix(x,nthread=1),pred_contribs=True)
            base,phi=raw[:,-1].astype(float),raw[:,:-1].astype(float)
        else:
            import shap
            exp=shap.TreeExplainer(self.model, feature_perturbation="tree_path_dependent")
            phi=exp.shap_values(x,check_additivity=True)
            base=np.full(len(x),float(np.ravel(exp.expected_value)[0]))
        # Group one-hot categories and the two explicit missingness flags back to original fields.
        result=pd.DataFrame({k:phi[:,np.asarray(GROUPS)==k].sum(axis=1) for k in FEATURES})
        actual=predict(self.model,x)
        if not np.allclose(result.sum(axis=1)+base,actual,rtol=2e-5,atol=.02):
            raise RuntimeError("TreeSHAP contributions did not reconstruct the estimate")
        result["base_tl_m2"]=base
        result["raw_tl_m2"]=actual
        return result

    def flags(self,df):
        checks=[(df[col].to_numpy()<lo)|(df[col].to_numpy()>hi) for col,(lo,hi) in self.ranges.items()]
        checks.extend(~df[col].isin(vals).to_numpy() for col,vals in self.levels.items())
        return np.sum(checks,axis=0)


def fit_spatial(df,progress=lambda msg:None,*,include_ridge=False):
    candidates = dict(CANDIDATES)
    if include_ridge:
        candidates["Log Ridge"] = [dict(alpha=v) for v in (15,30,60)]
    a=matrix(df)
    y=df[LABEL].to_numpy(dtype=float)
    if not np.isfinite(y).all() or np.std(y)<1e-8:
        raise Invalid("The training target needs nonconstant, finite prices.")
    groups=block_ids(df.x,df.y,BLOCK)
    if len(np.unique(groups))<6:
        raise Invalid("Spatial evaluation requires at least six occupied 8 km blocks for this design.")
    allrows=np.arange(len(df))
    trace=[]
    out=pd.DataFrame({"block":groups,"fold":np.zeros(len(df),int)})
    names=list(candidates)+["Training mean","Nested selection"]
    for name in names:
        out[name]=np.nan
    folds=[]
    for i,(tr,te,xtr,xte) in enumerate(folds_for(a,y,groups,allrows,5),1):
        progress(f"Spatial fold {i} of 5")
        inner=tuned(a,y,groups,tr,3,trace,f"outer_{i}",candidates)
        chosen=min(inner,key=lambda k:inner[k][1])
        out.loc[te,"fold"]=i
        out.loc[te,"Training mean"]=y[tr].mean()
        for name,(h,_) in inner.items():
            fitted=estimator(name,h).fit(xtr,y[tr])
            p=np.maximum(predict(fitted,xte),1.)
            out.loc[te,name]=p
            if chosen==name:
                out.loc[te,"Nested selection"]=p
        for name in names:
            folds.append(dict(fold=i,model=name,n_train=len(tr),n_test=len(te),
                              test_blocks=len(set(groups[te])),shared_blocks=0,
                              candidate=(candidates[name].index(inner[name][0])+1 if name in inner else None),
                              inner_winner=chosen,**metrics(y[te],out.loc[te,name])))
    if out.isna().any().any() or set(out.fold)!={1,2,3,4,5}:
        raise RuntimeError("Missing held-out predictions")
    results=[]
    for name in names:
        scores=metrics(y,out[name].to_numpy())
        scores["fold_rmse_sd"]=float(np.std([k["rmse"] for k in folds if k["model"]==name],ddof=1))
        results.append(dict(model=name,**scores))
    winner=min((r for r in results if r["model"] in candidates),key=lambda r:r["rmse"])["model"]
    progress(f"Refitting {winner} on all rows")
    best=tuned(a,y,groups,allrows,5,trace,"final",candidates)
    missing=medians(a)
    fitted=estimator(winner,best[winner][0]).fit(fill(a,missing),y)
    ranges={key:[float(df[key].min()),float(df[key].max())] for key in NUMERIC if df[key].notna().any()}
    levels={k:list(df[k].unique()) for k in CATEGORIES}
    model=Predictor(winner,fitted,missing,levels,ranges)
    info=dict(winner=winner,comparison=results,folds=folds,parameters=best[winner][0],
              n_blocks=int(len(set(groups))),block_m=BLOCK,n=len(df),
              abs_error_p90=float(np.quantile(np.abs(y-out["Nested selection"]),.9)))
    return model,info,out,pd.DataFrame(trace)
