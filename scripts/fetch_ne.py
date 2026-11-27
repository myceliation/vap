"""Fetch full-geometry rating inputs for every 1-degree tile that holds Northeast places.
Per tile (with a 0.25-degree margin): streams/rivers/canals and lakes with full geometry, springs,
settlements, protected-area polygons, coastline. Same inputs as the NJ-region atlas rater."""
import json, subprocess, time, os, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("RAW", os.path.join(HERE, "..", "ne_raw")); os.makedirs(OUT, exist_ok=True)
d = json.load(open(os.path.join(HERE, "..", "data", "ne", "places.json"))); fi = {f: i for i, f in enumerate(d["fields"])}
tiles = sorted({(int(r[fi["lat"]] // 1), int(r[fi["lon"]] // 1)) for r in d["rows"]})
EP = os.environ.get("OVERPASS", "https://maps.mail.ru/osm/tools/overpass/api/interpreter")
Q = {
 "water": '(way["waterway"~"^(river|stream|canal)$"]({bb});way["natural"="water"]({bb});relation["natural"="water"]({bb});node["natural"="spring"]({bb}););out body geom qt;',
 "land":  '(node["place"~"^(city|town|village|suburb|neighbourhood|quarter|hamlet)$"]({bb});relation["boundary"~"^(protected_area|national_park)$"]({bb});way["boundary"~"^(protected_area|national_park)$"]({bb});relation["leisure"="nature_reserve"]({bb});way["leisure"="nature_reserve"]({bb});way["natural"="coastline"]({bb}););out body geom qt;',
}
def run(job):
    (s, w), kind = job
    fn = os.path.join(OUT, f"{kind}_{s}_{w}.json")
    if os.path.exists(fn[:-5] + ".pkl.gz"): return "cached"
    if os.path.exists(fn):
        try: json.load(open(fn)); return "cached"
        except Exception: pass
    bb = f"{s-0.25},{w-0.25},{s+1.25},{w+1.25}"
    q = "[out:json][timeout:300];" + Q[kind].replace("{bb}", bb)
    for a in range(5):
        subprocess.run(["curl", "-s", "-m", "330", EP, "--data-urlencode", "data=" + q, "-o", fn])
        try: return len(json.load(open(fn))["elements"])
        except Exception: time.sleep(20 + a * 20)
    return "FAIL"
jobs = [(t, k) for t in tiles for k in Q]
with ThreadPoolExecutor(int(os.environ.get("THREADS", "2"))) as ex:
    for j, r in zip(jobs, ex.map(run, jobs)): print(j, r, flush=True)
