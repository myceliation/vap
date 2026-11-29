"""Basemap levels of detail. Simplifies site/data/base.json and lines.json in place (full detail, used from
zoom 10.5 in) and writes base_lo.json and lines_lo.json (coarse, used for the whole-region view).
Pre-simplifying keeps panning fast: the browser no longer simplifies about 300,000 vertices on every move."""
import json
from shapely.geometry import LineString
KEEP = ("frame", "countyLabels", "parkLabels")
def is_pts(o): return isinstance(o, list) and len(o) >= 2 and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in o[:3])
def simp(o, tol, nd, minlen=0):
    if is_pts(o):
        if len(o) < 4: return o
        closed = o[0] == o[-1]
        s = [[round(a, nd), round(b, nd)] for a, b in LineString(o).simplify(tol, preserve_topology=False).coords]
        if closed and s[0] != s[-1]: s.append(s[0])
        if closed and len(s) < 4: return None
        if minlen and LineString(s).length < minlen: return None
        return s if len(s) >= 2 else None
    if isinstance(o, list): return [x for x in (simp(v, tol, nd, minlen) for v in o) if x is not None]
    if isinstance(o, dict): return {k: simp(v, tol, nd, minlen) for k, v in o.items()}
    return o
def run(name, hi, lo):
    from polyencode import load as _pload
    d = _pload(f"site/data/{name}.json")
    full = {k: (v if k in KEEP else simp(v, hi, 5)) for k, v in d.items()}
    coarse = {k: (v if k in KEEP else simp(v, lo, 4, 0.004 if k in ("water", "parks", "rivers") else 0)) for k, v in full.items()}
    json.dump(full, open(f"site/data/{name}.json", "w"), separators=(",", ":"))
    json.dump(coarse, open(f"site/data/{name}_lo.json", "w"), separators=(",", ":"))
    print(name, "done")
run("base", 0.00025, 0.0015)
run("lines", 0.00015, 0.001)
