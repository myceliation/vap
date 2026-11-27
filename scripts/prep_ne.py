"""Convert raw Overpass tile JSON from fetch_ne.py into compact geometry pickles (no simplification),
then delete the JSON. Run repeatedly (or with --watch) while fetch_ne.py is downloading.
water_S_W.pkl.gz: {"ways": [(name, float64 array [[lat, lon], ...])], "lakes": [WKB lat/lon polygons], "springs": [(lat, lon)]}
land_S_W.pkl.gz:  {"places": [(lat, lon, name, place, pop)], "parks": [(WKB lat/lon polygon, name)], "coast": [float64 array]}"""
import glob, gzip, json, os, pickle, re, sys, time
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union
from shapely import wkb

RAW = os.environ.get("RAW", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ne_raw"))

def ring_lines(members):
    outer, inner = [], []
    for m in members:
        if m.get("type") != "way" or "geometry" not in m: continue
        pts = [(p["lon"], p["lat"]) for p in m["geometry"] if p]
        if len(pts) < 2: continue
        (inner if m.get("role") == "inner" else outer).append(LineString(pts))
    return outer, inner

def rel_polygon(e):
    outer, inner = ring_lines(e.get("members", []))
    if not outer: return None
    o = unary_union(list(polygonize(unary_union(outer))))
    if o.is_empty: return None
    if inner:
        i = unary_union(list(polygonize(unary_union(inner))))
        if not i.is_empty: o = o.difference(i)
    o = o.buffer(0)
    return None if o.is_empty else o

def way_polygon(e):
    g = [(p["lon"], p["lat"]) for p in e.get("geometry", []) if p]
    if len(g) > 3 and g[0] == g[-1]:
        p = Polygon(g).buffer(0)
        return None if p.is_empty else p
    return None

def prep(fn):
    kind = os.path.basename(fn).split("_")[0]
    els = json.load(open(fn))["elements"]
    if kind == "water":
        ways, lakes, springs = [], [], []
        for e in els:
            t = e.get("tags", {})
            if e["type"] == "node" and t.get("natural") == "spring": springs.append((e["lat"], e["lon"]))
            elif e["type"] == "way" and t.get("waterway"):
                a = np.array([(p["lat"], p["lon"]) for p in e.get("geometry", []) if p])
                if len(a) > 1: ways.append((t.get("name") or t["waterway"], a))
            elif t.get("natural") == "water":
                try: p = rel_polygon(e) if e["type"] == "relation" else way_polygon(e)
                except Exception: p = None
                if p is not None: lakes.append(wkb.dumps(p))
        out = {"ways": ways, "lakes": lakes, "springs": springs}
    else:
        places, parks, coast = [], [], []
        for e in els:
            t = e.get("tags", {})
            if e["type"] == "node" and t.get("place"):
                try: pop = int(re.sub(r"[^0-9]", "", t.get("population", "") or "") or 0)
                except ValueError: pop = 0
                places.append((e["lat"], e["lon"], t.get("name", ""), t["place"], pop))
            elif t.get("natural") == "coastline" and e["type"] == "way":
                a = np.array([(p["lat"], p["lon"]) for p in e.get("geometry", []) if p])
                if len(a) > 1: coast.append(a)
            elif t.get("boundary") in ("protected_area", "national_park") or t.get("leisure") == "nature_reserve":
                try: p = rel_polygon(e) if e["type"] == "relation" else way_polygon(e)
                except Exception: p = None
                if p is not None: parks.append((wkb.dumps(p), t.get("name", "")))
        out = {"places": places, "parks": parks, "coast": coast}
    with gzip.open(fn[:-5] + ".pkl.gz", "wb") as f: pickle.dump(out, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.remove(fn)

def once():
    n = 0
    for fn in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        if time.time() - os.path.getmtime(fn) < 20: continue  # still downloading
        try: prep(fn); n += 1; print("prepped", os.path.basename(fn), flush=True)
        except json.JSONDecodeError: pass  # incomplete or an error page; fetch_ne retries it
        except Exception as ex: print("fail", fn, ex, flush=True)
    return n

if __name__ == "__main__":
    if "--watch" in sys.argv:
        while True:
            once(); time.sleep(30)
    else:
        once()
