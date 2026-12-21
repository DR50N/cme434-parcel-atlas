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
