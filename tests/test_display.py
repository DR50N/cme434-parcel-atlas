"""Cross-check display transport against the immutable 160 m grid and native images."""
import gzip
from io import BytesIO

import numpy as np
import pytest
from PIL import Image
import rasterio as rio

from atlas.cartography import CUTS
from atlas.display import FOLDER


@pytest.mark.parametrize("group",["all","low","middle","high"])
def test_exact_cell_transport(geo,run,client,group):
    r=client.get("/api/display/cells?group="+group)
    assert r.status_code==200 and r.headers["X-Model-Version"]=="S01"
    a=np.frombuffer(gzip.decompress(r.data),dtype=np.uint8).reshape(geo.shape)
    assert (a[~geo.mask]==0).all()
    b=a[geo.mask]
    index=run.grid["index"]
    assert np.array_equal(b&7,np.digitize(index,CUTS)+1)
    assert np.array_equal((b&8)>0,run.grid["weak"])
    keep=dict(all=index>0,low=index<90,middle=(index>=90)&(index<115),high=index>=115)[group]
    assert np.array_equal((b&16)==0,keep)
    assert geo.shape==(550,563)
    assert tuple(geo.transform)[:6]==(160.,0.,423360.,0.,-160.,4604160.)


def test_mesh_transport(geo,client):
    r=client.get('/api/display/relief')
    assert r.status_code==200
    a=gzip.decompress(r.data)
    n=3200**2
    assert len(a)==3*n+2*1125*1100
    z=np.frombuffer(a,dtype='<i2',count=n)
    mask=np.frombuffer(a,offset=2*n,count=n,dtype=np.uint8)
    assert mask.sum()==4483872
    assert z[mask>0].min()==747 and z[mask>0].max()==19979
    with rio.open(FOLDER/'surface.tif') as dem:
        assert np.array_equal(z,dem.read(1).ravel())
    assert np.array_equal(np.frombuffer(a,offset=3*n,dtype='<i2'),geo.data[8].ravel())


@pytest.mark.parametrize("path,size", [("texture.jpg",2400),("detail.jpg?x=7552&y=0",2048),
    ("raster/paper.jpg",390),("raster/terrain.jpg",390),("raster/satellite.jpg",390)])
def test_local_map_image(client,path,size,caplog):
    if path.startswith('raster'):
        path+="?w=390&h=390&l=3629930&r=3635050&b=5039713&t=5044833"
    r=client.get("/api/display/"+path)
    assert r.status_code==200
    im=Image.open(BytesIO(r.data))
    assert im.size==(size,size) and np.asarray(im).std()>2
    assert "avoid being treated as NoData" not in caplog.text


@pytest.mark.parametrize("path",['raster/paper.jpg','raster/paper.jpg?w=5000&h=390&l=3629930&r=3635050&b=5039713&t=5044833',
    'raster/paper.jpg?w=390&h=390&l=NaN&r=3635050&b=5039713&t=5044833','raster/foo.jpg','detail.jpg?x=-1&y=1',
    'detail.jpg?x=0&y=7553','vectors?zoom=10','vectors?west=32&south=41&east=33&north=42&zoom=19','cells?group=unknown'])
def test_bad_requests(client,path):
    assert client.get("/api/display/"+path).status_code==400


def test_local_credits(client):
    assert b'WorldDEM-30' in client.get("/notices").data
    assert b'Permissive' in client.get("/licence/footprints").data
