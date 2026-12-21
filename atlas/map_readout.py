"""Read-only cartographic metadata. The display samples existing model outputs without refitting."""
import json
import numpy as np
import shapely as sh
from .cartography import CUTS
from .geo import TO_LL
from .intake import coordinates


def context_features(geo):
    """Simplified, attributed context for orientation. Never used as an input to a distance."""
    g=geo.vectors
    keep=((g.kind=="road")&(g.road_type!="tertiary"))|(g.kind=="river")
    lines=g.loc[keep,["kind","geometry"]].copy()
    lines.geometry=lines.geometry.simplify(60)
    lines=lines.to_crs(4326)
    lines.geometry=sh.set_precision(lines.geometry.to_numpy(),.00001)
    lines=lines[~lines.geometry.is_empty]
    towns=g.loc[(g.kind=="town") & ~g.within(geo.area),["place","geometry"]].to_crs(4326)
    return dict(contextLines=json.loads(lines.to_json(drop_id=True)),
                surroundings=json.loads(towns.to_json(drop_id=True)),
                locator=json.loads((geo.folder/"locator.geojson").read_bytes()))


def distribution(grid):
    bands=np.digitize(np.asarray(grid["index"],dtype="float32"),CUTS)
    return np.bincount(bands,minlength=len(CUTS)+1).tolist()


class GridReadout:
    def __init__(self,geo):
        self.geo=geo
        self.order=np.full(geo.mask.shape,-1,dtype=np.int32)
        self.order[geo.mask]=np.arange(int(geo.mask.sum()))

    def inspect(self,request,grid,version):
        lon,lat=coordinates(request)
        x,y=self.geo.project(lon,lat)
        if not np.isfinite(x) or not np.isfinite(y):
            return dict(version=version,status="outside")
        x,y=float(x),float(y)
        meta=dict(version=version,x=x,y=y)
        if not self.geo.contains(x,y):
            return dict(**meta,status="outside")
        col,row=(~self.geo.transform) @ (x,y)
        row,col=int(np.floor(row)),int(np.floor(col))
        if row<0 or col<0 or row>=self.order.shape[0] or col>=self.order.shape[1]:
            return dict(**meta,status="edge")
        i=int(self.order[row,col])
        if i<0:
            return dict(**meta,status="edge")
        g=self.geo.grid.iloc[i]
        reasons=[]
        if grid["nearest_m"][i]>5000:
            reasons.append("over 5 km from a sample")
        if grid["flags"][i]>0:
            reasons.append("beyond training range")
        if bool(g.dem_edge):
            reasons.append("filled terrain")
        if g.water_share>.5:
            reasons.append("majority water")
        centre=TO_LL.transform(float(g.x),float(g.y))
        return dict(**meta,status="cell",row=row,column=col,centre=[centre[1],centre[0]],
                    unit=float(grid["unit"][i]),index=float(grid["index"][i]),
                    limited=bool(grid["weak"][i]),reasons=reasons,nearest_m=float(grid["nearest_m"][i]),
                    elevation_m=float(g.elevation_m),slope_deg=float(g.slope_deg),ndvi=float(g.ndvi))
