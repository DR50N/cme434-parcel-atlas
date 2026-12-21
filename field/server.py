"""Small stateless WSGI service. No training rows, database, cookies or remote APIs."""
import base64,csv,hashlib,io,json,math,os
from pathlib import Path
import sys
from . import geography
from functools import lru_cache
from .lab import Lab, InputError, encode
import numpy as np
from PIL import Image
from pyproj import Transformer
from waitress import serve

HERE=Path(__file__).resolve().parent
LAY=HERE.parent/'data/layers'
M=json.loads((HERE/'ridge.json').read_text('utf-8'))
W=M['weights']
path=LAY/'grid_features.npz'
if hashlib.sha256(path.read_bytes()).hexdigest()!=M['sha256']:
    raise RuntimeError('Public feature grid checksum mismatch')
with np.load(path,allow_pickle=False) as z:
    a=z['features'].astype(np.float32)
    names=z['columns'].tolist()
    step=int(z['step'])
x,y=a[:,0],a[:,1]
xmin,ymax=float(x.min()),float(y.max())
cc=((x-xmin)/step).astype(int)
rr=((ymax-y)/step).astype(int)
height,width=int(rr.max()+1),int(cc.max()+1)
lookup=np.full((height,width),-1,dtype=np.int32)
lookup[rr,cc]=np.arange(len(x))
to_xy=Transformer.from_crs(4326,32636,always_xy=True)
to_ll=Transformer.from_crs(32636,4326,always_xy=True)
def tr(k,v):
    return np.log1p(v) if k in M['log1p'] else v
base=np.full(len(x),M['bias'])
for j,k in enumerate(names[2:-1],2):
    base+=W[k]*tr(k,a[:,j].astype(float))
if len(x)!=157631 or not np.isfinite(base).all() or step!=160:raise RuntimeError('Invalid grid')
dense=np.zeros(len(x),bool)
for u,v in M['supported_blocks']:
    dense|=((x//10000==u)&(y//10000==v))
safe=dense&(a[:,-1]==0)&(a[:,names.index('water_share')]<=.5)
towns=[]
for town in json.loads((LAY/'towns.geojson').read_text('utf8'))['features']:
    u,v=to_xy.transform(*town['geometry']['coordinates'])
    towns.append([town['properties']['place'],(u-xmin)/step+.5,(ymax-v)/step+.5])
def attr(zone='Konut',area=500,emsal=1,gabari=9.5,weights=W):
    return (weights[zone]+weights['area_m2']*math.log1p(float(np.float32(area)))+
            weights['emsal']*float(np.float32(emsal))+weights['gabari_m']*float(np.float32(gabari)))
def amount(v):return np.maximum(1,np.expm1(v))
rates=amount(base+attr())
med=float(np.median(rates))
indices=rates*100/med
palette=['#183f63','#247f92','#7db9ad','#efe1b4','#e59657','#ac412c']
def png(colors,classes,mask=None):
    rgba=np.zeros((height,width,4),np.uint8)
    rgba[rr,cc,:3]=np.array([list(bytes.fromhex(s[1:])) for s in colors],dtype=np.uint8)[classes]
    rgba[rr,cc,3]=255 if mask is None else mask.astype(np.uint8)*255
    b=io.BytesIO()
    Image.fromarray(rgba).save(b,'PNG')
    return b.getvalue()
meta=dict(west=xmin-step/2,north=ymax+step/2,version='R06',model='Log Ridge',n=184,cells=len(x),step=step,width=width,height=height,
          median=med,towns=towns,zones=M['zones'],support_cells=int(safe.sum()),support_pct=round(float(safe.mean()*100),1),palette=palette)
files={'/':('text/html; charset=utf-8',(HERE/'index.html').read_bytes()),
       '/app.js':('text/javascript; charset=utf-8',(HERE/'app.js').read_bytes()),
       '/style.css':('text/css; charset=utf-8',(HERE/'style.css').read_bytes()),
       '/health':('application/json',json.dumps(dict(ok=True,mode='field-public',**meta)).encode()),
       '/index.png':('image/png',png(palette,np.digitize(indices,[40,70,100,150,250]))),
       '/support.png':('image/png',png(['#c5cfcd','#087967'],safe.astype(int)))}
def number(d,k,lo,hi):
    n=d[k]
    if isinstance(n,bool) or not isinstance(n,(int,float)) or not lo<=n<=hi:raise ValueError(k)
    return n
def quote(d,fit=None):
    if not isinstance(d,dict) or set(d)-{'col','row','lon','lat','area','zone','emsal','height','ask','park','transit'}:raise ValueError()
    if 'lon' in d:
        u,v=to_xy.transform(number(d,'lon',31,34),number(d,'lat',40,42))
        col,row=round((u-xmin)/step),round((ymax-v)/step)
    else:
        col,row=number(d,'col',0,width-1),number(d,'row',0,height-1)
    if type(row)!=int or type(col)!=int or not (0<=row<height and 0<=col<width):raise ValueError()
    i=int(lookup[row,col])
    if i<0:raise ValueError()
    zone=d['zone']
    if zone not in M['zones']:raise ValueError()
    area=number(d,'area',1,1000000)
    e=number(d,'emsal',0,10)
    h=number(d,'height',0,100)
    weights=fit['weights'] if fit else W
    surface=fit['surface'] if fit else base
    log=surface[i]+attr(zone,area,e,h,weights)
    park,transit=float(a[i,names.index('park_m')]),float(a[i,names.index('transit_m')])
    index=float(indices[i])
    if fit:
        park,transit=fit['features'].get(i,(park,transit))
        index=float(amount(surface[i]+attr(weights=weights))*100/fit['median'])
    rate=float(amount(log));total=area*rate
    for key in ('park','transit'):
        if key in d:
            k=key+'_m'
            log+=weights[k]*(math.log1p(number(d,key,0,100000))-math.log1p(park if key=='park' else transit))
    gap=100*(number(d,'ask',1,1e12)/total-1) if 'ask' in d else None
    lon,lat=to_ll.transform(float(x[i]),float(y[i]))
    warnings=[]
    if not safe[i]:warnings.append('Sparse 10 km block, water or terrain flag.')
    if not (190<=area<=28517 and .05<=e<=3 and 3.5<=h<=30.5):warnings.append('Parcel inputs outside the fitted range.')
    if rate>38650 or rate<59:warnings.append('Estimate outside the observed price range.')
    return dict(row=row,col=col,lon=lon,lat=lat,unit=rate,total=total,index=index,
                scenario=float(amount(log)),gap=gap,verdict=None if gap is None else
                'Underpriced' if gap < -15.00000001 else 'Overpriced' if gap>15.00000001 else 'Fair',
                warnings=warnings,park=park,transit=transit)
state=sys.modules[__name__]
lab=Lab(state)
files['/terrain.png']=('image/png',geography.terrain(state))
if (HERE/'sentinel.jpg').is_file():
    files['/sentinel.jpg']=('image/jpeg',(HERE/'sentinel.jpg').read_bytes())
packages={'/R06-Konut.zip':'Konut','/R06-Tarla.zip':'Tarla','/R06-Diger.zip':'Di\u011fer'}

@lru_cache(maxsize=3)
def package(zone):
    return geography.archive(state,zone)

for kind,rows in dict(lab.examples,evaluation=lab.evaluation).items():
    for fmt,mime_type in [('csv','text/csv'),('geojson','application/geo+json')]:
        files[f'/{kind}.{fmt}']=(mime_type+'; charset=utf-8',encode(rows,fmt).encode())
files['/lab.js']=('text/javascript; charset=utf-8',(HERE/'lab.js').read_bytes())
# Build once from the same public baseline as /lab. Never embed request data.
def build_page():
    def b64(data):
        return base64.b64encode(data).decode('ascii')

    def digest(text):
        return b64(hashlib.sha256(text.encode()).digest())

    point=dict(lat=41.19554,lon=32.623115,area=500,zone='Konut',emsal=1,height=9.5)
    grid=lab.handle({})
    index=grid.pop('index')
    validation=json.loads((HERE/'validation.json').read_text('utf8'))
    study=[dict(method=name,r2=1-row['sse']/validation['sst'],
                rmse=math.sqrt(row['sse']/validation['n']),mae=row['sae']/validation['n'])
           for name,row in validation['models'].items()]
    data=dict(meta=meta,grid=grid,study=study,coverage=b64(files['/support.png'][1]),
              point=point,estimate=lab.handle(dict(point=point)))
    payload=json.dumps(data,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    js="(()=>{\n"+'\n'.join((HERE/name).read_text('utf8') for name in ('app.js','lab.js','atlas.js','frame.js'))+"\n})();"
    css=(HERE/'style.css').read_text('utf8')+'\n#preview{width:100%;height:auto}#preview:not([hidden])+canvas{display:none}'
    html=files['/'][1].decode().replace('INDEX_IMAGE',index).replace('ATLAS_DATA',payload)
    html=html.replace('<!-- atlas-style -->',f'<style>{css}</style>')
    html=html.replace('<!-- atlas-script -->',f'<script>{js}</script>')
    policy=f"script-src 'self' 'sha256-{digest(js)}'; style-src 'self' 'sha256-{digest(css)}'; "
    return (files['/'][0],html.encode()),policy

files['/'],page_policy=build_page()

def app(env,start):
    p=env['PATH_INFO'];method=env['REQUEST_METHOD']
    status='200 OK';mime='application/json'
    if method in ('GET','HEAD') and p in files:mime,b=files[p]
    elif method in ('GET','HEAD') and p in packages:
        mime,b='application/zip',package(packages[p])
    elif method=='POST' and p in ('/quote','/lab'):
        try:
            length=int(env.get('CONTENT_LENGTH') or 0)
            if not 0<length<=(260000 if p=="/lab" else 4096) or env.get('CONTENT_TYPE','').split(';')[0]!='application/json':raise ValueError()
            data=json.loads(env['wsgi.input'].read(length))
            result=lab.handle(data) if p=='/lab' else quote(data)
            b=json.dumps(result,allow_nan=False).encode()
        except InputError as error:
            status='400 Bad Request';b=json.dumps(dict(error=str(error))).encode()
        except (csv.Error,json.JSONDecodeError):
            status='400 Bad Request';b=b'{"error":"Invalid CSV or GeoJSON syntax."}'
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError,IndexError):
            status='400 Bad Request';b=b'{"error":"Choose a cell inside the province and check the input limits."}'
    else:status='404 Not Found';b=b'{}'
    start(status,[('Content-Type',mime),('Content-Length',str(len(b))),('Cache-Control','no-store'),
        ('Referrer-Policy','no-referrer'),('X-Content-Type-Options','nosniff'),
        ('Content-Security-Policy',page_policy+"default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")])
    return [] if method=='HEAD' else [b]
if __name__=='__main__':
    serve(app,host='0.0.0.0' if os.environ.get('RENDER') else '127.0.0.1',port=int(os.environ.get('PORT','8462')),
          threads=3,max_request_body_size=270000,expose_tracebacks=False)

