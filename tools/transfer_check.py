"""Stress-test spatial transfer by leaving an additional 1 km gap around every validation site.

Keep the five original test folds. Re-tune every family only inside the remaining
training data. This diagnostic never changes the deployed family, surface or ranks.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.model_selection import GroupKFold

from atlas.config import OUT, LAYERS, LABEL
from atlas.geo import Geography
from atlas.pipeline import reopen, write_json
from atlas.model import CANDIDATES, matrix, medians, fill, estimator, predict, metrics

GAP=1000


def separated(xy,train,valid,radius):
    """Keep only points strictly farther than radius from every held-out site."""
    d=cKDTree(xy[valid]).query(xy[train])[0]
    return train[d>radius]


def split_arrays(x,y,xy,groups,train,valid):
    if len(set(groups[train])&set(groups[valid])):
        raise ValueError("A block was split between training and validation.")
    eligible=separated(xy,train,valid,GAP)
    if len(eligible)<20 or len(set(groups[eligible]))<3:
        raise ValueError("Too few training sites after the spatial exclusion. Inspect the sampling pattern.")
    m=medians(x[eligible])
    return eligible,fill(x[eligible],m),fill(x[valid],m),y[eligible],y[valid]


def assess(run,output):
    a=run.listings
    xy=a[["x","y"]].to_numpy()
    x=matrix(a)
    y=a[LABEL].to_numpy()
    groups=a.block.to_numpy()
    pred=pd.DataFrame({"sample_id":a.sample_id,"fold":a.fold})
    details=[]
    trace=[]
    for k in range(1,6):
        train=np.flatnonzero(a.fold.to_numpy()!=k)
        test=np.flatnonzero(a.fold.to_numpy()==k)
        ok,Xt,Xv,yt,yv=split_arrays(x,y,xy,groups,train,test)
        folds=[split_arrays(x,y,xy,groups,ok[tr],ok[va])
               for tr,va in GroupKFold(3).split(x[ok],y[ok],groups[ok])]
        best={}
        for family,options in CANDIDATES.items():
            errors=[]
            for j,h in enumerate(options,1):
                sq=[]
                for _,xa,xb,ya,yb in folds:
                    model=estimator(family,h).fit(xa,ya)
                    sq.extend((np.maximum(1,predict(model,xb))-yb)**2)
                rmse=float(np.sqrt(np.mean(sq)))
                errors.append(rmse)
                trace.append(dict(fold=k,family=family,candidate=j,inner_rmse=rmse))
            best[family]=min(errors)
            chosen=options[int(np.argmin(errors))]
            model=estimator(family,chosen).fit(Xt,yt)
            pred.loc[test,family]=np.maximum(1,predict(model,Xv))
        win=min(best,key=best.get)
        pred.loc[test,"Nested selection"]=pred.loc[test,win]
        pred.loc[test,"Training mean"]=yt.mean()
        nearest=cKDTree(xy[ok]).query(xy[test])[0]
        assert (nearest>GAP).all()
        details.append(dict(fold=k,n_original=len(train),removed=len(train)-len(ok),
                     retained=len(ok),tested=len(test),min_distance_m=float(nearest.min()),inner_winner=win,
                     nested_rmse=metrics(yv,pred.loc[test,"Nested selection"].to_numpy())["rmse"]))
        print("Buffered split",k,details[-1],flush=True)
    names=list(CANDIDATES)+["Training mean","Nested selection"]
    if pred[names].isna().any().any():
        raise ValueError("Missing predictions in the sensitivity check")
    scores={k:metrics(y,pred[k].to_numpy()) for k in names}
    unbuffered={row["model"]:row["rmse"] for row in run.summary["comparison"]}
    for k in names:
        scores[k]["change_pct"]=100*(scores[k]["rmse"]/unbuffered[k]-1)
    report=dict(mode=run.summary["mode"],version=run.summary["version"],input_digest=run.summary["input_digest"],
                radius_m=GAP,folds=details,scores=scores)
    output=Path(output)
    output.mkdir(exist_ok=True,parents=True)
    pred.to_csv(output/"buffered_predictions.csv",index=False)
    pd.DataFrame(trace).to_csv(output/"buffered_tuning.csv",index=False)
    write_json(output/"buffered_check.json",report)
    print("Pooled results",scores)
    return report


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--run",type=Path,default=OUT/"simulation")
    ap.add_argument("--layers",type=Path,default=LAYERS)
    args=ap.parse_args()
    assess(reopen(Geography(args.layers),args.run),args.run/"course")
