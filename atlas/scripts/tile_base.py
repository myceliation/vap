"""Cut the full-detail basemap (site/data/base.json, lines.json; made by make_lod.py) into 1-degree cells,
site/data/b/<lat>_<lon>.json and site/data/l/<lat>_<lon>.json, so the page loads only the cells in view when
zoomed in. The whole-region view keeps using base_lo.json and lines_lo.json. Coordinates are [lat, lon]."""
import json, math, os
from shapely.geometry import Polygon, LineString, box, MultiPolygon, MultiLineString, GeometryCollection
from shapely.validation import make_valid

from polyencode import load as _pload
B = _pload("site/data/base.json"); LN = _pload("site/data/lines.json")
f = B["frame"]; la0, lo0, la1, lo1 = math.floor(f[0]), math.floor(f[1]), math.floor(f[2]), math.floor(f[3])
POLY = ("land", "water", "parks"); LINE = ("rivers", "motorway", "trunk", "counties", "states")
def polys(g):
    if g.is_empty: return []
    if isinstance(g, Polygon): g = [g]
    elif isinstance(g, (MultiPolygon, GeometryCollection)): g = [x for x in g.geoms if isinstance(x, Polygon)]
    else: return []
    out = []
    for p in g:
        if p.area < 1e-9: continue
        out.append([[[round(a, 5), round(b, 5)] for a, b in p.exterior.coords]] + [[[round(a, 5), round(b, 5)] for a, b in r.coords] for r in p.interiors])
    return out
def lines(g):
    if g.is_empty: return []
    if isinstance(g, LineString): g = [g]
    elif isinstance(g, (MultiLineString, GeometryCollection)): g = [x for x in g.geoms if isinstance(x, LineString)]
    else: return []
    return [[[round(a, 5), round(b, 5)] for a, b in x.coords] for x in g if len(x.coords) > 1]
# build geometries once
G = {}
for k in POLY:
    gs = []
    for p in B[k]:
        if not p or not p[0] or len(p[0]) < 4: continue
        try:
            g = Polygon(p[0], [r for r in p[1:] if len(r) >= 4])
            if not g.is_valid: g = make_valid(g)
            gs.append(g)
        except Exception: pass
    G[k] = gs
for k in LINE: G[k] = [LineString(x) for x in B[k] if len(x) > 1]
RL = {k: [(r, LineString(r["g"])) for r in LN[k] if len(r["g"]) > 1] for k in ("rails", "roads")}
os.makedirs("site/data/b", exist_ok=True); os.makedirs("site/data/l", exist_ok=True)
for sub in ("b", "l"):
    for x in os.listdir(f"site/data/{sub}"): os.remove(f"site/data/{sub}/{x}")
idx = []
from shapely.strtree import STRtree
TR = {k: STRtree(v) for k, v in G.items() if v}; TRL = {k: STRtree([g for _, g in v]) for k, v in RL.items() if v}
for la in range(la0, la1 + 1):
    for lo in range(lo0, lo1 + 1):
        cb = box(la, lo, la + 1, lo + 1); out = {}; n = 0
        for k, tr in TR.items():
            acc = []
            for i in tr.query(cb):
                g = G[k][i].intersection(cb)
                acc += polys(g) if k in POLY else lines(g)
            out[k] = acc; n += len(acc)
        lo_ = {}
        for k, tr in TRL.items():
            acc = []
            for i in tr.query(cb):
                r, g = RL[k][i]
                for seg in lines(g.intersection(cb)): acc.append({**{kk: v for kk, v in r.items() if kk != "g"}, "g": seg})
            lo_[k] = acc; n += len(acc)
        if not n: continue
        key = f"{la}_{lo}"; idx.append(key)
        json.dump(out, open(f"site/data/b/{key}.json", "w"), separators=(",", ":"))
        json.dump(lo_, open(f"site/data/l/{key}.json", "w"), separators=(",", ":"))
json.dump(idx, open("site/data/b/index.json", "w"))
tot = sum(os.path.getsize(f"site/data/{s}/{k}.json") for s in ("b", "l") for k in idx)
print("basemap cells", len(idx), "total MB", round(tot / 1e6, 1))
