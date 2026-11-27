"""Build base.json: land, water, rivers, parks, roads, county and state lines, clipped to the region frame."""
import json, glob, pickle, sys, os, math
from shapely.geometry import LineString, Polygon, MultiPolygon, box, Point, MultiLineString
from shapely.ops import unary_union, polygonize, linemerge
from shapely.strtree import STRtree
sys.path.insert(0, os.path.dirname(__file__))
from geo import rel_polygon

UNION = pickle.load(open("raw/union.pkl", "rb"))
REGION = pickle.load(open("raw/region.pkl", "rb"))
STATES = pickle.load(open("raw/states.pkl", "rb"))
minx, miny, maxx, maxy = UNION.bounds
F = box(minx - 0.35, miny - 0.25, maxx + 0.35, maxy + 0.25)

def load(kind):
    els = {}
    for f in glob.glob(f"raw/b/{kind}_*.json"):
        for e in json.load(open(f))["elements"]:
            els[(e["type"], e["id"])] = e
    return list(els.values())

def coords(g, nd=4):
    if g.is_empty: return []
    if g.geom_type == "Polygon":
        return [[[round(y, nd), round(x, nd)] for x, y in r.coords] for r in [g.exterior, *g.interiors]]
    if g.geom_type == "LineString":
        return [[round(y, nd), round(x, nd)] for x, y in g.coords]
    raise ValueError(g.geom_type)

def polys(g):
    if g.is_empty: return []
    if g.geom_type == "Polygon": return [g]
    return [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]

def lines(g):
    if g.is_empty: return []
    if g.geom_type == "LineString": return [g]
    out = []
    for p in getattr(g, "geoms", []):
        out += lines(p)
    return out

def wl(e):
    return LineString([(p["lon"], p["lat"]) for p in e["geometry"] if p])

# ---- land from coastline (land on the left of coastline direction)
coast = [wl(e) for e in load("coast")+load("coastfull") if len(e.get("geometry", [])) > 1]
print("coast ways", len(coast))
segs = []
for ls in coast:
    c = list(ls.coords)
    for a, b in zip(c, c[1:]):
        segs.append((a, b))
segl = [LineString(s) for s in segs]
tree = STRtree(segl)
cl = unary_union([l.intersection(F) for l in coast if l.intersects(F)])
faces = list(polygonize(unary_union([F.exterior, cl])))
land = []
for f in faces:
    p = f.representative_point()
    i = tree.nearest(p)
    (ax, ay), (bx, by) = segs[i]
    cross = (bx - ax) * (p.y - ay) - (by - ay) * (p.x - ax)
    if cross > 0:
        land.append(f)
LAND = unary_union(land).simplify(0.0004)
print("land faces", len(faces), "land polys", len(polys(LAND)))

# ---- water bodies
wat = []; riv = []
for e in load("water"):
    t = e.get("tags", {})
    if t.get("waterway") == "river" and e["type"] == "way":
        riv.append(wl(e)); continue
    try:
        if e["type"] == "relation":
            p = rel_polygon(e)
        else:
            g = [(q["lon"], q["lat"]) for q in e["geometry"] if q]
            p = Polygon(g).buffer(0) if len(g) > 3 and g[0] == g[-1] else None
    except Exception:
        p = None
    if p is not None and not p.is_empty and p.area > 8e-5:
        wat.append(p)
WATER = unary_union(wat).intersection(F).intersection(LAND.buffer(0.001)).simplify(0.0007)
RIV = linemerge(unary_union([r for r in riv if r.intersects(F)]))
RIV = RIV.intersection(F).simplify(0.0008)
print("water polys", len(polys(WATER)), "river lines", len(lines(RIV)))

# ---- parks / protected land
pk = []; pnames = []
for e in load("parks"):
    try:
        if e["type"] == "relation":
            p = rel_polygon(e)
        else:
            g = [(q["lon"], q["lat"]) for q in e["geometry"] if q]
            p = Polygon(g).buffer(0) if len(g) > 3 and g[0] == g[-1] else None
    except Exception:
        p = None
    if p is not None and not p.is_empty and p.area > 3e-4:
        pk.append(p)
        if p.area > 4e-3 and e.get("tags", {}).get("name"):
            rp = p.representative_point()
            if F.contains(rp): pnames.append((e["tags"]["name"], round(rp.y, 3), round(rp.x, 3), p.area))
PARKS = unary_union(pk).intersection(F).intersection(LAND).simplify(0.0009)
pnames.sort(key=lambda x: -x[3]); seen = set(); plab = []
for n, y, x, a in pnames:
    if n in seen: continue
    seen.add(n); plab.append([n, y, x, 1 if a > 0.02 else 2])
print("park polys", len(polys(PARKS)), "labels", len(plab))

# ---- roads
mw = []; tr = []
for e in load("roads"):
    if len(e.get("geometry", [])) < 2: continue
    (mw if e["tags"].get("highway") == "motorway" else tr).append(wl(e))
def merge(ls, tol):
    g = linemerge(unary_union([l for l in ls if l.intersects(F)])).intersection(F)
    # collapse dual carriageways: buffer-centerline is costly; simplify and drop tiny bits
    out = [l.simplify(tol) for l in lines(g) if l.length > 0.004]
    return out
MW = merge(mw, 0.0008); TR = merge(tr, 0.0009)
print("motorway parts", len(MW), "trunk parts", len(TR))

# ---- admin
import time; t0=time.time()
LS = LAND.simplify(0.003)
CTY = unary_union([c["poly"].boundary.simplify(0.0006) for c in REGION]).intersection(LS)
print("county clip", round(time.time()-t0,1))
stb = unary_union([p.boundary.simplify(0.0006) for p in STATES.values() if p is not None]).intersection(F).intersection(LS)
REG = UNION.simplify(0.001)
clab = []
for c in REGION:
    q = c["poly"].intersection(LS)
    rp = q.representative_point() if not q.is_empty else c["poly"].representative_point()
    clab.append([c["name"].replace(" County", "").replace(" Planning Region", ""), round(rp.y, 3), round(rp.x, 3)])

out = {
    "frame": [round(F.bounds[1], 3), round(F.bounds[0], 3), round(F.bounds[3], 3), round(F.bounds[2], 3)],
    "land": [coords(p) for p in polys(LAND)],
    "water": [coords(p) for p in polys(WATER) if p.area > 6e-5],
    "rivers": [coords(l) for l in lines(RIV) if l.length > 0.03],
    "parks": [coords(p) for p in polys(PARKS) if p.area > 2e-4],
    "motorway": [coords(l) for l in MW],
    "trunk": [coords(l) for l in TR],
    "counties": [coords(l) for l in lines(CTY)],
    "states": [coords(l) for l in lines(stb)],
    "region": [coords(p) for p in polys(REG)],
    "countyLabels": clab,
    "parkLabels": plab[:60],
}
json.dump(out, open("site/data/base.json", "w"), separators=(",", ":"))
print("base.json", os.path.getsize("site/data/base.json") // 1024, "KB")
