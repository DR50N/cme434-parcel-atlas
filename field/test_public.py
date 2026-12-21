import unittest,io,json
from .server import app,meta,quote,indices,np
class PublicTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(lat=41.19554,lon=32.623115,area=500,zone='Konut',emsal=1,height=9.5)
    def call(self,p,data=None):
        b=json.dumps(data).encode() if data is not None else b''
        codes=[]
        env={'PATH_INFO':p,'REQUEST_METHOD':'POST' if b else 'GET','CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(b)),'wsgi.input':io.BytesIO(b)}
        value=b''.join(app(env,lambda status,headers:codes.append(status)))
        return int(codes[0][:3]),value
    def test_grid(self):
        self.assertAlmostEqual(float(np.median(indices)),100)
        self.assertEqual(meta['cells'],157631)
        self.assertAlmostEqual(meta['median'],844.783687,places=3)
        for path in ['/index.png','/support.png']:
            self.assertTrue(self.call(path)[1].startswith(b'\x89PNG'))
    def test_profile(self):
        r=quote(self.row)
        self.assertAlmostEqual(r['unit'],19751.21635,places=2)
        for factor,label in [(.84,'Underpriced'),(.85,'Fair'),(1.15,'Fair'),(1.16,'Overpriced')]:
            self.assertEqual(quote(dict(self.row,ask=r['total']*factor))['verdict'],label)
        self.assertGreater(quote(dict(self.row,park=20))['scenario'],r['unit'])
        self.assertEqual(self.call('/quote',self.row)[0],200)
    def test_invalid(self):
        for change in [dict(lat=0),dict(area=0),dict(emsal=None),dict(zone='Ticaret'),dict(lat=float('nan')),dict(height=True),dict(extra='x')]:
            self.assertEqual(self.call('/quote',dict(self.row,**change))[0],400)
    def test_no_records(self):
        for path in ['/api/state','/api/parcels','/api/export/points','/field/ridge.json','/../README.md','/api/train']:
            self.assertEqual(self.call(path)[0],404)
        self.assertFalse(set(meta)&{'labels','points','weights','prices','addresses'})
if __name__=='__main__':unittest.main()
