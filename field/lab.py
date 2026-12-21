"""Stateless public training lab. All fixtures come from the open grid."""
import base64
import csv
import hashlib
import io
import json
import math
from datetime import datetime, timezone

import numpy as np
from .pooled import update

LABEL = ('lon','lat','area','zone','emsal','height','ask')
FEATURE = ('lon','lat','park','transit')
LIMIT = 100


class InputError(ValueError):
    pass


def parse(text, kind):
    fields = {'listings':LABEL,'features':FEATURE}.get(kind)
    if not fields or not isinstance(text,str) or len(text)>60000:
        raise InputError('Choose listings or features and a file under 60 KB.')
    text = text.lstrip('\ufeff').strip()
    if text.startswith('{'):
        doc = json.loads(text)
        if set(doc)!={'type','features'} or doc.get('type')!='FeatureCollection' or not isinstance(doc.get('features'),list):
            raise InputError('Expected a GeoJSON FeatureCollection.')
        rows = []
        for n,f in enumerate(doc['features'],1):
            geom=f.get('geometry') if isinstance(f,dict) else None
            if not isinstance(geom,dict) or set(f)!={'type','geometry','properties'} or set(geom)!={'type','coordinates'} or geom.get('type')!='Point' or f.get('type')!='Feature':
                raise InputError(f'Row {n}: use a Point geometry.')
            coords=geom.get('coordinates')
            props=f.get('properties')
            if not isinstance(coords,list) or len(coords)!=2 or not isinstance(props,dict) or set(props)!=set(fields[2:]):
                raise InputError(f'Row {n}: expected [longitude, latitude] and properties '+', '.join(fields[2:]))
            rows.append(dict(props,lon=coords[0],lat=coords[1]))
    else:
        reader=csv.DictReader(io.StringIO(text),strict=True)
        if sorted(reader.fieldnames or [])!=sorted(fields):
            raise InputError('Expected CSV columns: '+', '.join(fields))
        rows=list(reader)
    if not 1<=len(rows)<=LIMIT:
        raise InputError('Provide 1 to 100 data rows.')
    for n,row in enumerate(rows,1):
        if set(row)!=set(fields):
            raise InputError(f'Row {n}: check column count.')
        for key in fields:
            if key=='zone':
                if not isinstance(row[key],str): raise InputError(f'Row {n}: expected a zoning name.')
                continue
            try:
                if isinstance(row[key],bool): raise ValueError
                row[key]=float(row[key])
                if not math.isfinite(row[key]): raise ValueError
            except (TypeError,ValueError):
                raise InputError(f'Row {n}: {key} must be a finite number.') from None
    return rows


def encode(rows, fmt):
    if fmt=='csv':
        out=io.StringIO()
        w=csv.DictWriter(out,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
        return out.getvalue()
    return json.dumps(dict(type='FeatureCollection',features=[
        dict(type='Feature',geometry=dict(type='Point',coordinates=[r['lon'],r['lat']]),
             properties={k:v for k,v in r.items() if k not in ('lon','lat')})
        for r in rows]),ensure_ascii=False)


class Lab:
    def __init__(self, s):
        self.s=s
        rng=np.random.default_rng(434)
        pool=np.flatnonzero(s.safe & (s.rates>200) & (s.rates<9000))
        self.sample=[]
        for j,i in enumerate(rng.choice(pool,120,replace=False)):
            lon,lat=s.to_ll.transform(float(s.x[i]),float(s.y[i]))
            row=dict(lon=round(lon,6),lat=round(lat,6),area=[300,500,800,1200,2000][j%5],
                     zone=s.M['zones'][j%3],emsal=[.5,1,1.5][j%3],height=9.5)
            row['ask']=round(s.quote(row)['total']*rng.uniform(.67,1.37))
            self.sample.append(row)
        # Evaluation cells are disjoint from search, template and benchmark sites.
        available=np.setdiff1d(pool,[self.cell(r) for r in self.sample])
        self.evaluation=[]
        for j,i in enumerate(rng.choice(available,12,replace=False)):
            lon,lat=s.to_ll.transform(float(s.x[i]),float(s.y[i]))
            row=dict(lon=round(lon,6),lat=round(lat,6),area=600+j*50,
                     zone=s.M['zones'][j%3],emsal=1.,height=9.5)
            row['ask']=round(s.quote(row)['total']*rng.uniform(.65,1.4))
            self.evaluation.append(row)
        self.browse=self.sample[:72]
        self.test=self.sample[72:108]
        self.examples={'listings':self.sample[108:],
                       'features':[dict(lon=r['lon'],lat=r['lat'],park=80,transit=200) for r in self.browse[:8]]}
        self.keys=s.names[2:-1]+['area_m2','emsal','gabari_m']+s.M['zones']
        if self.keys!=s.M['columns']:
            raise ValueError('Update columns disagree with fitted model')
        self.prior=np.array([s.W[k] for k in self.keys])

        self.holdout={self.cell(r) for r in self.test}
        self.before=self.score(None)

    def cell(self,r):
        q=self.s.quote(dict(lon=r['lon'],lat=r['lat'],area=500,zone='Konut',emsal=1,height=9.5))
        return int(self.s.lookup[q['row'],q['col']])

    def score(self,fit):
        y=np.array([r['ask']/r['area'] for r in self.test])
        p=np.array([self.s.quote(r,fit)['unit'] for r in self.test])
        return self.metrics(y,p)

    def design(self,rows,features):
        s=self.s
        values=[]
        blocks=[]
        for row in rows:
            i=self.cell(row)
            blocks.append((int(s.x[i]//8000),int(s.y[i]//8000)))
            obs=dict(zip(s.names[2:-1],map(float,s.a[i,2:-1])))
            if i in features:obs['park_m'],obs['transit_m']=features[i]
            obs.update(area_m2=row['area'],emsal=row['emsal'],gabari_m=row['height'])
            obs.update({k:float(k==row['zone']) for k in s.M['zones']})
            values.append([s.tr(k,obs[k]) for k in self.keys])
        return np.array(values),np.array([r['ask']/r['area'] for r in rows]),blocks

    def solve(self,X,y):
        residual=np.log1p(y)-self.s.M['bias']-X@self.prior
        db,dw=update(self.s.M['pooled'],self.s.M['n'],X,residual)
        return self.s.M['bias']+db,self.prior+dw

    @staticmethod
    def metrics(y,pred):
        mse=float(np.mean((y-pred)**2))
        return dict(rmse=math.sqrt(mse),mae=float(np.mean(np.abs(y-pred))),
                    r2=1-mse/float(np.var(y)) if np.var(y)>1e-12 else None)

    def evaluate(self,text,fit,added):
        if not fit:raise InputError('Add update labels or features before evaluating.')
        rows=parse(text,'listings')
        used={self.cell(r) for r in (added or self.browse)} | set(fit['features'])
        seen=set()
        for j,row in enumerate(rows,1):
            try:
                i=self.cell(row)
                self.s.quote(row)
            except (ValueError,OverflowError):
                raise InputError(f'Evaluation row {j}: check coordinates and lot limits.') from None
            if i in used or i in seen or i in self.holdout:
                raise InputError(f'Evaluation row {j}: use a separate, unused grid cell.')
            seen.add(i)
        _,y,blocks=self.design(rows,{})
        def score(model):
            return self.metrics(y,np.array([self.s.quote(r,model)['unit'] for r in rows]))
        return dict(n=len(y),blocks=len(set(blocks)),before=score(None),after=score(fit))

    def validate(self,added,features):
        if len(added)<3:return None
        X,y,blocks=self.design(added,features)
        groups=sorted(set(blocks))
        if len(groups)<3:return None
        folds=min(5,len(groups))
        fold=np.array([groups.index(b)%folds for b in blocks])
        # Both scores refer to exactly the same uploaded examples.
        original=np.array([self.s.quote(r)['unit'] for r in added])
        updated=np.empty(len(y))
        for j in range(folds):
            test=fold==j
            bias,coef=self.solve(X[~test],y[~test])
            updated[test]=self.s.amount(bias+X[test]@coef)
        return dict(folds=folds,blocks=len(groups),n=len(y),
                    before=self.metrics(y,original),after=self.metrics(y,updated))

    def train(self,uploads):
        s=self.s
        if not isinstance(uploads,dict) or set(uploads)-set(self.examples):
            raise InputError('Invalid update type.')
        features={}
        added=[]
        for kind,text in uploads.items():
            seen=set()
            for n,r in enumerate(parse(text,kind),1):
                try:
                    i=self.cell(r)
                except (ValueError,OverflowError):
                    raise InputError(f'Row {n}: longitude and latitude must fall inside the province grid.') from None
                if i in seen or i in self.holdout:
                    raise InputError(f'Row {n}: duplicate or reserved evaluation cell.')
                seen.add(i)
                if kind=='features':
                    if not all(0<=r[k]<=100000 for k in ('park','transit')):
                        raise InputError(f'Row {n}: distances must be 0–100000 metres.')
                    features[i]=(r['park'],r['transit'])
                else:
                    try: s.quote(r)
                    except ValueError:
                        raise InputError(f'Row {n}: check area, zoning, height, Emsal and asking price against the form limits.') from None
                    added.append(r)
        if not uploads: return None,[]
        train=added or self.browse
        X,y,_=self.design(train,features)
        bias,coef=self.solve(X,y)
        weights=dict(zip(self.keys,coef))
        surface=np.full(len(s.x),bias)
        for j,k in enumerate(s.names[2:-1],2):
            surface+=weights[k]*s.tr(k,s.a[:,j].astype(float))
        for i,pair in features.items():
            for k,v in zip(('park_m','transit_m'),pair):
                surface[i]+=weights[k]*(math.log1p(v)-math.log1p(float(s.a[i,s.names.index(k)])))
        fit=dict(surface=surface,weights=weights,features=features,training=len(y))
        fit['median']=float(np.median(s.amount(surface+s.attr(weights=weights))))
        return fit,added

    def handle(self,data):
        s=self.s
        if not isinstance(data,dict) or set(data)-{'uploads','zone','point','band'}:
            raise InputError('Invalid request.')
        uploads=data.get('uploads',{})
        if not isinstance(uploads,dict):raise InputError('Invalid uploads.')
        uploads=uploads.copy()
        evaluation=uploads.pop('evaluation',None)
        fit,added=self.train(uploads)
        independent=self.evaluate(evaluation,fit,added) if evaluation is not None else None
        zone=data.get('zone','Konut')
        if zone not in s.M['zones']:raise InputError('Unknown zoning.')
        if 'point' in data:
            from .geography import describe
            return describe(s,s.quote(data['point'],fit),zone,fit,data['point'])
        v=s.amount(fit['surface']+s.attr(zone,weights=fit['weights'])) if fit else s.amount(s.base+s.attr(zone))
        median=float(np.median(v))
        idx=v*100/median
        band=data.get('band','')
        if band not in ('','0','1','2','3','4','5'):
            raise InputError('Unknown prediction class.')
        prices=[400,800,1500,3000,6000]
        mask=np.digitize(v,prices)==int(band) if band else None
        def layer(arr,bins):
            return base64.b64encode(s.png(s.palette,np.digitize(arr,bins),mask)).decode()
        version='R06'
        if fit:
            version+='+1.4.0-'+hashlib.sha256(json.dumps(uploads,sort_keys=True).encode()).hexdigest()[:12]
        items=[]
        for j,r in enumerate(self.browse+added):
            q=s.quote(r,fit)
            items.append(dict(**r,**{k:q[k] for k in ('row','col','unit','gap','verdict')},
                              id=f'S{j+1:02}' if j<72 else f'U{j-71:02}'))
        return dict(items=items,evaluation=independent,version=version,median=median,zone=zone,
                    cv=self.validate(added,fit['features']) if added else None,
                    date=datetime.now(timezone.utc).date().isoformat() if fit else '2026-12-21',
                    training=fit['training'] if fit else 0,before=self.before,after=self.score(fit),
                    index=layer(idx,[40,70,100,150,250]),price=layer(v,prices))
