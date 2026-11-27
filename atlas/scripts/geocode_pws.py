"""Look up deactivated EPA camp/resort water systems by name + city via Nominatim (1 req/s), cache results.
Accepts a hit only if it is a camp/leisure/tourism/landuse/natural/amenity feature whose name shares most tokens."""
import csv, glob, json, re, subprocess, time, urllib.parse, os
CAMPRE = re.compile(r"\bCAMP(S|GROUND|GROUNDS|SITE)?\b|CAMPGROUND|SCOUT|YMCA|YWCA|4-H|\bCYO\b|BIBLE CONF|RETREAT|COUNCIL", re.I)
RESORTRE = re.compile(r"RESORT|HOTEL|LODGE|COUNTRY CLUB|BUNGALOW", re.I)
STOP = set("CAMP CAMPGROUND CAMPGROUNDS THE INC LLC AT OF AND RESORT PARK FAMILY RV T/A TA".split())
def toks(s): return {t for t in re.findall(r"[A-Z0-9']+", re.sub(r"\(.*?\)|#\s*\d+", " ", (s or "").upper())) if t not in STOP and len(t) > 2}
cache = json.load(open("raw/geocache_pws.json")) if os.path.exists("raw/geocache_pws.json") else {}
import pickle
from shapely.geometry import Point
U = pickle.load(open("raw/union.pkl", "rb")).buffer(0.05)
ZC = {}
for line in open(glob.glob("raw/zcta/*.txt")[0]):
    f_ = line.rstrip("\n").split("\t")
    if f_[0].isdigit(): ZC[f_[0]] = (float(f_[-2]), float(f_[-1]))
todo = {}
for f in glob.glob("raw/sdwis/*_TNCWS_inactive.csv"):
    st = os.path.basename(f)[:2]
    for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
        nm = r.get("pws_name") or ""
        if not (CAMPRE.search(nm) or RESORTRE.search(nm)): continue
        base = re.sub(r"^(T/A|TA)\s+", "", re.sub(r"\s*(\(.*?\)|#\s*\d+|-\s*#?\d+|WELL\s*#?\d+|- .*)$", "", nm.upper())).strip()
        z = (r.get("zip_code") or "")[:5]
        if z not in ZC or not U.contains(Point(ZC[z][1], ZC[z][0])): continue
        todo[f"{base}|{(r.get('city_name') or '').strip()}|{st}"] = (base, (r.get("city_name") or "").strip(), st)
print(len(todo), "to look up;", sum(1 for k in todo if k in cache), "cached", flush=True)
n = 0
for key, (base, city, st) in todo.items():
    if key in cache: continue
    q = f"{base.title()}, {city.title()}, {st}" if city else f"{base.title()}, {st}"
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 3, "countrycodes": "us", "extratags": 0})
    r = subprocess.run(["curl", "-s", "-m", "20", "-A", "DecayAtlas/0.1 (github.com/myceliation)", url], capture_output=True, text=True)
    hit = None
    try:
        for d in json.loads(r.stdout):
            if d.get("class") in ("leisure", "tourism", "landuse", "natural", "amenity", "building", "historic") and len(toks(base) & toks(d.get("name") or d.get("display_name", "").split(",")[0])) >= max(1, len(toks(base)) // 2):
                hit = [float(d["lat"]), float(d["lon"]), d.get("display_name", "")[:120], d.get("class"), d.get("type")]; break
    except Exception: pass
    cache[key] = hit; n += 1
    if n % 50 == 0: json.dump(cache, open("raw/geocache_pws.json", "w")); print(n, "done", sum(1 for v in cache.values() if v), "found", flush=True)
    time.sleep(1.1)
json.dump(cache, open("raw/geocache_pws.json", "w")); print("finished", sum(1 for v in cache.values() if v), "found of", len(cache))
