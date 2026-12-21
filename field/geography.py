"""Public cell descriptions and georeferenced baseline exports only."""
import hashlib
import io
import json
import zipfile

import numpy as np
from PIL import Image, TiffImagePlugin


def describe(s, result, zone, fit, point):
    row, col = result['row'], result['col']
    i = s.lookup[row, col]
    x, y = float(s.x[i]), float(s.y[i])
    d = s.step / 2
    ring = [list(s.to_ll.transform(x+dx, y+dy)) for dx, dy in
            [(-d,-d),(d,-d),(d,d),(-d,d),(-d,-d)]]
    flags = []
    if not s.dense[i]:
        flags.append('Fewer than five study sites in the 10 km block')
    if s.a[i,-1]:
        flags.append('Elevation edge')
    if s.a[i,s.names.index('water_share')] > .5:
        flags.append('Water fraction above 50%')
    weights = fit['weights'] if fit else s.W
    surface = fit['surface'] if fit else s.base
    reference = float(s.amount(surface[i]+s.attr(zone,weights=weights)))
    offset = None
    if 'lon' in point:
        u,v = s.to_xy.transform(point['lon'],point['lat'])
        offset = float(np.hypot(u-x,v-y))
    features = {key:float(s.a[i,j]) for j,key in enumerate(s.names) if 2 <= j < len(s.names)-1}
    features.update(park_m=result['park'],transit_m=result['transit'])
    result['cell'] = dict(features=features,
        ring=ring, easting=x, northing=y, snap_m=offset, flags=flags,
        supported=bool(s.safe[i]), reference=reference, zone=zone,
        elevation_m=float(s.a[i,s.names.index('elevation_m')]),
        slope_deg=float(s.a[i,s.names.index('slope_deg')]))
    return result


def terrain(s):
    # Two lossless bytes per centre, in decimetres. Alpha masks the study boundary.
    z = np.rint(s.a[:,s.names.index('elevation_m')]*10).astype(np.uint16)
    rgba = np.zeros((s.height,s.width,4),dtype=np.uint8)
    rgba[s.rr,s.cc,0] = z >> 8
    rgba[s.rr,s.cc,1] = z & 255
    rgba[s.rr,s.cc,3] = 255
    out = io.BytesIO()
    Image.fromarray(rgba).save(out,'PNG')
    return out.getvalue()


def geotiff(s, values, description):
    grid = np.full((s.height,s.width),-9999,dtype=np.float32)
    grid[s.rr,s.cc] = values
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    tags[270] = description
    tags[33550] = (float(s.step),float(s.step),0.)
    tags[33922] = (0.,0.,0.,s.xmin-s.step/2,s.ymax+s.step/2,0.)
    # GeoTIFF 1.1, projected, PixelIsArea, EPSG:32636, metres.
    tags[34735] = (1,1,1,4,1024,0,1,1,1025,0,1,1,3072,0,1,32636,3076,0,1,9001)
    tags[42113] = '-9999'
    out = io.BytesIO()
    Image.fromarray(grid).save(out,format='TIFF',tiffinfo=tags)
    return out.getvalue()


def archive(s, zone):
    rates = s.amount(s.base+s.attr(zone))
    median = float(np.median(rates))
    layers = {
        'price.tif': geotiff(s,rates,'R06 reference asking rate, TRY per square metre'),
        'index.tif': geotiff(s,rates*100/median,'R06 reference index, province median = 100'),
        'support.tif': geotiff(s,s.safe,'R06 support screen: 1 passes, 0 limited')
    }
    root = 'https://github.com/DR50N/cme434-parcel-atlas/blob/main/'
    metadata = dict(
        study_area='Karabuk province, Turkiye', model='R06 Log Ridge', date='2026-12-21',
        scope='Unfiltered baseline. Excludes user updates. Asking prices, not transactions or appraisals.',
        profile=dict(zone=zone,area_m2=500,emsal=1,height_m=9.5), median_TRY_m2=median,
        projection='EPSG:32636', pixel='Area', step_m=s.step, nodata=-9999,
        cells=len(rates), supported_cells=int(s.safe.sum()),
        support_rule='At least 5 study sites per 10 km block, no DEM edge, water share <= 0.5. Not a probability.',
        interpretation='Centre prediction assigned to each cell. No cadastral boundaries. No independent public-grid accuracy estimate.',
        sources=root+'docs/SOURCES.md', methods=root+'field/README.md', grid_sha256=s.M['sha256'],
        model_sha256=hashlib.sha256((s.HERE/'ridge.json').read_bytes()).hexdigest(),
        sha256={k:hashlib.sha256(v).hexdigest() for k,v in layers.items()})
    layers['metadata.json'] = json.dumps(metadata,indent=2,allow_nan=False).encode()
    layers['NOTICE.md'] = (s.LAY.parent/'display'/'NOTICE.md').read_bytes()
    layers['SOURCES.md'] = (s.HERE.parent/'docs'/'SOURCES.md').read_bytes()
    out = io.BytesIO()
    with zipfile.ZipFile(out,'w') as archive:
        for name,content in layers.items():
            archive.writestr(zipfile.ZipInfo(name),content,compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()
