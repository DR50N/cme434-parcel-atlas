import unittest
import json
import io
from .server import lab, files, app
from .lab import parse, InputError


class UpdateTests(unittest.TestCase):
    def post(self,data):
        body=json.dumps(data).encode()
        status=[]
        env={'PATH_INFO':'/lab','REQUEST_METHOD':'POST','CONTENT_LENGTH':str(len(body)),
             'CONTENT_TYPE':'application/json','wsgi.input':io.BytesIO(body)}
        result=b''.join(app(env,lambda code,h:status.append(code)))
        return int(status[0][:3]),json.loads(result)

    def template(self,k,fmt):
        return files['/'+k+'.'+fmt][1].decode()

    def test_formats_and_outputs(self):
        baseline=lab.handle({})
        self.assertEqual(len(baseline['items']),72)
        self.assertEqual(baseline['before'],baseline['after'])
        for kind in ('listings','features'):
            for fmt in ('csv','geojson'):
                with self.subTest(kind=kind,fmt=fmt):
                    src=self.template(kind,fmt)
                    self.assertEqual(parse(src,kind),lab.examples[kind])
                    status,r=self.post({'uploads':{kind:src}})
                    self.assertEqual(status,200)
                    for field in ('median','version','price','index','after'):
                        self.assertNotEqual(baseline[field],r[field])
                    self.assertEqual(len(r['items']),84 if kind=='listings' else 72)
        self.assertEqual(lab.handle({}),baseline)

    def test_combined_and_edited_features(self):
        row=lab.browse[0].copy()
        both={k:self.template(k,'csv') for k in lab.examples}
        _,q=self.post({'point':row,'uploads':both})
        self.assertEqual((q['park'],q['transit']),(80,200))
        _,r=self.post({'uploads':both})
        self.assertAlmostEqual(r['items'][0]['unit'],q['unit'])
        self.assertNotEqual(lab.handle({'zone':'Tarla'})['price'],lab.handle({})['price'])

    def test_rejection(self):
        head='lon,lat,park,transit\n'
        row=self.template('features','csv').splitlines()[1]
        for text in ('','wrong,columns','{',head+'0,0,5,6',head+'41,32,5,6',
                     head+'32,41,NaN,10',head+row+'\n'+row,head+(row+'\n')*101,
                     '{"type":"FeatureCollection","features":[{}]}'):
            with self.subTest(text=text[:12]):
                self.assertEqual(self.post({'uploads':{'features':text}})[0],400)
        self.assertEqual(self.post({'uploads':{'listings':self.template('features','csv')}})[0],400)
        self.assertEqual(self.post({'point':[]})[0],400)

    def test_no_public_rows(self):
        self.assertEqual(set(r['id'][0] for r in lab.handle({})['items']),{'S'})
        self.assertFalse(any(p in files for p in ('/ridge.json','/api/parcels','/data')))

    def test_regularized_refit(self):
        import numpy as np
        rows=lab.examples['listings']
        X,y,blocks=lab.design(rows,{})
        b,w=lab.solve(X,y)
        self.assertEqual(len(w),26)
        self.assertGreater(np.count_nonzero(abs(w-lab.prior)>1e-9),20)
        # Factorized old objective plus new rows, solved by QR/SVD.
        m=lab.s.M['pooled']
        design=np.column_stack((np.ones(len(y)),(X-m['center'])/m['scale']))
        rhs=np.log1p(y)-lab.s.M['bias']-X@lab.prior
        a=np.zeros((27,27))
        a[0,0]=np.sqrt(lab.s.M['n'])
        a[1:,1:]=np.linalg.cholesky(m['gram']).T
        delta=np.linalg.lstsq(np.vstack([design,a]),np.r_[rhs,np.zeros(27)],rcond=None)[0]
        np.testing.assert_allclose(b+X@w,lab.s.M['bias']+X@lab.prior+design@delta)
        fit,_=lab.train({'listings':self.template('listings','csv')})
        np.testing.assert_allclose([lab.s.quote(r,fit)['unit'] for r in rows],
                                   lab.s.amount(b+X@w),rtol=1e-6)

    def test_spatial_validation(self):
        rows=lab.examples['listings']
        self.assertIsNone(lab.validate(rows[:2],{}))
        r=lab.validate(rows,{})
        self.assertEqual(r['n'],12)
        self.assertEqual(r['folds'],5)
        self.assertGreaterEqual(r['blocks'],5)
        self.assertGreater(r['after']['rmse'],0)
        const=[dict(v,ask=v['area']*1000) for v in rows]
        self.assertIsNone(lab.validate(const,{})['after']['r2'])

    def test_map_classes(self):
        import base64
        import numpy as np
        from PIL import Image
        def mask(r,k):
            return np.asarray(Image.open(io.BytesIO(base64.b64decode(r[k]))))[:,:,3]>0
        base=lab.handle({})
        counts=np.zeros_like(mask(base,'price'),dtype=int)
        for band in range(6):
            r=lab.handle({'band':str(band)})
            self.assertEqual(r['median'],base['median'])
            np.testing.assert_array_equal(mask(r,'price'),mask(r,'index'))
            counts+=mask(r,'price')
        np.testing.assert_array_equal(counts,mask(base,'price'))
        self.assertEqual(self.post({'band':'6'})[0],400)
        updated=lab.handle({'uploads':{'listings':self.template('listings','csv')}})
        self.assertRegex(updated['version'],r'^R06\+1\.4\.0-[a-f0-9]{12}$')

    def test_extra_geojson_metadata_rejected(self):
        for level in range(3):
            doc=json.loads(self.template('listings','geojson'))
            feature=doc['features'][0]
            [doc,feature,feature['geometry']][level]['extra']='unexpected'
            self.assertEqual(self.post({'uploads':{'listings':json.dumps(doc)}})[0],400)

    def test_unseen_labels_do_not_train(self):
        from .lab import encode
        train=self.template('listings','csv')
        base=lab.handle({'uploads':{'listings':train}})
        for fmt in ['csv','geojson']:
            held=encode(lab.browse[:6],fmt)
            r=lab.handle({'uploads':{'listings':train,'evaluation':held}})
            self.assertEqual(r['evaluation']['n'],6)
            for k in ['version','median','price','index','items','cv','after']:
                self.assertEqual(base[k],r[k])
        for payload in [{'evaluation':held},{'evaluation':train,'listings':train},
                        {'evaluation':held,'features':self.template('features','csv')}]:
            self.assertEqual(self.post({'uploads':payload})[0],400)
