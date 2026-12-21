"""Moran tests with explicit row-standardised directed k-nearest-neighbour weights."""
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from .config import SEED


def knn(coords,k):
    if len(coords)<=k or k<1:
        raise ValueError("Too few distinct coordinates for the requested neighbourhood.")
    dist,indices=cKDTree(coords).query(coords,k=k+1)
    if np.min(dist[:,1])<1e-7:
        raise ValueError("Coincident locations need review.")
    return indices[:,1:]


def benjamini_hochberg(p):
    order=np.argsort(p)
    q=np.zeros(len(p))
    v=np.asarray(p)[order]*len(p)/np.arange(1,len(p)+1)
    q[order]=np.minimum(1,np.minimum.accumulate(v[::-1])[::-1])
    return q


def standardise(values):
    v=np.asarray(values,dtype=float)
    if not np.isfinite(v).all() or np.std(v)<1e-10:
        raise ValueError("Moran's I requires finite, nonconstant values.")
    return (v-v.mean())/v.std()


def global_moran(values,coords,k=8,reps=999,seed=SEED):
    z=standardise(values)
    nn=knn(coords,k)
    rng=np.random.default_rng(seed)
    expected=-1/(len(z)-1)
    statistic=float(np.mean(z*z[nn].mean(axis=1)))
    extreme=0
    for start in range(0,reps,64):
        y=np.array([rng.permutation(z) for _ in range(min(64,reps-start))])
        perm=(y*y[:,nn].mean(axis=2)).mean(axis=1)
        extreme+=int(np.sum(np.abs(perm-expected)>=abs(statistic-expected)-1e-12))
    return dict(I=statistic,expected=expected,k=k,permutations=reps,p=(extreme+1)/(reps+1))


def local_moran(values,coords,k=8,reps=9999,seed=SEED):
    """Standardised local I, two-sided conditional randomisation around E[I_i | z_i].
    Common random ranks across locations keep draws without replacement inside each neighbourhood.
    """
    z=standardise(values)
    nn=knn(coords,k)
    lag=z[nn].mean(axis=1)
    local=z*lag
    rng=np.random.default_rng(seed)
    ranks=np.stack([rng.choice(len(z)-1,k,replace=False) for _ in range(reps)])
    p=np.empty(len(z))
    for i,zi in enumerate(z):
        # Removing the focal observation maps ranks i...n-2 to i+1...n-1.
        draws=zi*z[ranks+(ranks>=i)].mean(axis=1)
        expected=-(zi**2)/(len(z)-1)
        p[i]=(1+np.count_nonzero(np.abs(draws-expected)>=abs(local[i]-expected)-1e-12))/(1+reps)
    q=benjamini_hochberg(p)
    quads=np.where(z>=0,np.where(lag>=0,"HH","HL"),np.where(lag>=0,"LH","LL"))
    return pd.DataFrame({"local_i":local,"local_p":p,"local_q":q,"lag_z":lag,
                         "quadrant":quads,"lisa":np.where(q<=.05,quads,"NS")})


def weight_scores(df):
    """Illustrative preferences, separated from market regression. Each score is a benefit."""
    discount=np.clip((.3-df.gap_pct.to_numpy()/100)/.6,0,1)
    access=1-np.clip(df.road_m.to_numpy()/2500,0,1)
    grade=1-np.clip(df.slope_deg.to_numpy()/25,0,1)
    factors=np.stack([discount,access,grade],axis=1)
    weights=np.array([.55,.30,.15])
    score=factors@weights
    rng=np.random.default_rng(SEED)
    varying=rng.uniform(.8,1.2,(500,3))*weights
    alt=factors@(varying/varying.sum(axis=1,keepdims=True)).T
    ranks=np.argsort(np.argsort(-alt,axis=0,kind="stable"),axis=0,kind="stable")+1
    return pd.DataFrame(dict(preference=100*score,rank_lo=np.floor(np.percentile(ranks,5,axis=1)).astype(int),
                             rank_hi=np.ceil(np.percentile(ranks,95,axis=1)).astype(int)))
