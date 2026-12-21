"""Stateless public training lab. All fixtures come from the open grid."""
import base64
import csv
import hashlib
import io
import json
import math
from datetime import datetime, timezone

import numpy as np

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
        if doc.get('type')!='FeatureCollection' or not isinstance(doc.get('features'),list):
            raise InputError('Expected a GeoJSON FeatureCollection.')
        rows = []
        for n,f in enumerate(doc['features'],1):
            geom=f.get('geometry') if isinstance(f,dict) else None
            if not isinstance(geom,dict) or geom.get('type')!='Point' or f.get('type')!='Feature':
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
        self.browse=self.sample[:72]
        self.test=self.sample[72:108]
        self.examples={'listings':self.sample[108:],
                       'features':[dict(lon=r['lon'],lat=r['lat'],park=80,transit=200) for r in self.browse[:8]]}
        self.xy=np.column_stack(((s.x-s.x.mean())/30000,(s.y-s.y.mean())/30000))
        self.holdout={self.cell(r) for r in self.test}
        self.before=self.score(None)

    def cell(self,r):
        q=self.s.quote(dict(lon=r['lon'],lat=r['lat'],area=500,zone='Konut',emsal=1,height=9.5))
        return int(self.s.lookup[q['row'],q['col']])

    def score(self,fit):
        y=np.array([r['ask']/r['area'] for r in self.test])
        p=np.array([self.s.quote(r,fit)['unit'] for r in self.test])
        e=np.mean((p-y)**2)
        return dict(rmse=float(np.sqrt(e)),r2=float(1-e/np.var(y)))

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
        # Ridge regression of log-price residuals. Penalize movement away from R05.
        # Fixed, disjoint synthetic examples let a feature-only edit be refitted.
        shift=np.zeros(len(s.x))
        for i,pair in features.items():
            for k,v in zip(('park_m','transit_m'),pair):
                shift[i]+=s.W[k]*(math.log1p(v)-math.log1p(float(s.a[i,s.names.index(k)])))
        train=added or self.browse
        ids=np.array([self.cell(r) for r in train])
        design=np.column_stack((np.ones(len(ids)),self.xy[ids]))
        target=np.array([math.log1p(r['ask']/r['area'])-s.base[i]-
                         s.attr(r['zone'],r['area'],r['emsal'],r['height']) for i,r in zip(ids,train)])-shift[ids]
        coef=np.linalg.solve(design.T@design+15*np.eye(3),design.T@target)
        shift+=coef[0]+coef[1]*self.xy[:,0]+coef[2]*self.xy[:,1]
        fit=dict(shift=shift,features=features,training=len(ids))
        fit['median']=float(np.median(s.amount(s.base+shift+s.attr())))
        return fit,added

    def handle(self,data):
        s=self.s
        if not isinstance(data,dict) or set(data)-{'uploads','zone','point'}:
            raise InputError('Invalid request.')
        uploads=data.get('uploads',{})
        fit,added=self.train(uploads)
        if 'point' in data:
            return s.quote(data['point'],fit)
        zone=data.get('zone','Konut')
        if zone not in s.M['zones']:raise InputError('Unknown zoning.')
        v=s.amount(s.base+s.attr(zone)+(fit['shift'] if fit else 0))
        median=float(np.median(v))
        idx=v*100/median
        def layer(arr,bins):
            return base64.b64encode(s.png(s.palette,np.digitize(arr,bins))).decode()
        version='R05'
        if fit:
            version+='+'+hashlib.sha256(json.dumps(uploads,sort_keys=True).encode()).hexdigest()[:8]
        items=[]
        for j,r in enumerate(self.browse+added):
            q=s.quote(r,fit)
            items.append(dict(**r,**{k:q[k] for k in ('row','col','unit','gap','verdict')},
                              id=f'S{j+1:02}' if j<72 else f'U{j-71:02}'))
        return dict(items=items,version=version,median=median,zone=zone,
                    date=datetime.now(timezone.utc).date().isoformat() if fit else '2026-12-21',
                    training=fit['training'] if fit else 0,before=self.before,after=self.score(fit),
                    index=layer(idx,[40,70,100,150,250]),price=layer(v,[400,800,1500,3000,6000]))
