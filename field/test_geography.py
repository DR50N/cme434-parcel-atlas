"""Exercise public science exports without any private sources."""
import hashlib
import io
import json
import unittest
import zipfile

import numpy as np
from PIL import Image
from . import server as s


class GeographyTests(unittest.TestCase):
    def test_zone_reference_is_independent_of_lot(self):
        point = dict(lat=41.19554, lon=32.623115, zone='Konut', area=321, emsal=2, height=6)
        for zone in s.M['zones']:
            result = s.lab.handle(dict(point=point, zone=zone))
            c = result['cell']
            self.assertEqual(len(c['features']),20)
            self.assertLessEqual(c['snap_m'],80*np.sqrt(2))
            self.assertEqual(c['ring'][0],c['ring'][-1])
            x,y = s.to_xy.transform(*zip(*c['ring']))
            np.testing.assert_allclose(x,c['easting']+np.array([-80,80,80,-80,-80]),rtol=0,atol=.001)
            np.testing.assert_allclose(y,c['northing']+np.array([-80,-80,80,80,-80]),rtol=0,atol=.001)
            ref = s.quote(dict(point,zone=zone,area=500,emsal=1,height=9.5))
            self.assertAlmostEqual(ref['unit'],c['reference'])
            self.assertEqual(c['supported'],not c['flags'])

    def test_grid_archives(self):
        self.assertEqual(set(s.packages.values()),set(s.M['zones']))
        for zone in s.M['zones']:
            v = s.amount(s.base+s.attr(zone))
            with zipfile.ZipFile(io.BytesIO(s.package(zone))) as archive:
                self.assertIsNone(archive.testzip())
                meta = json.loads(archive.read('metadata.json'))
                self.assertEqual(meta['profile']['zone'],zone)
                for name,values in [('index',100*v/np.median(v)),('price',v),('support',s.safe)]:
                    file = name+'.tif'
                    raw = archive.read(file)
                    self.assertEqual(hashlib.sha256(raw).hexdigest(),meta['sha256'][file])
                    with Image.open(io.BytesIO(raw)) as image:
                        self.assertEqual(image.tag_v2[33922][3:5],(s.xmin-80,s.ymax+80))
                        self.assertEqual(image.tag_v2[33550][:2],(160,160))
                        self.assertIn(32636,image.tag_v2[34735])
                        data = np.asarray(image)
                        np.testing.assert_array_equal(data==-9999,s.lookup<0)
                        np.testing.assert_array_equal(data[s.rr,s.cc],values.astype('float32'))

    def test_display_alignment(self):
        with Image.open(io.BytesIO(s.files['/sentinel.jpg'][1])) as image:
            self.assertEqual(image.size,(4*s.width,4*s.height))
        rgba = np.asarray(Image.open(io.BytesIO(s.files['/terrain.png'][1])))
        np.testing.assert_array_equal(rgba[:,:,3]>0,s.lookup>=0)
        z = (rgba[:,:,0].astype(float)*256+rgba[:,:,1])/10
        np.testing.assert_allclose(z[s.rr,s.cc],s.a[:,s.names.index('elevation_m')],atol=.051,rtol=0)
        self.assertEqual(s.meta['support_cells'],31042)
