"""Shared explorer lists: three shared Google Maps lists and one shared Google Earth project of abandoned places,
saved by the user and a friend. Each pin is matched against places already on the map (within 120 m); a match
gets a note, anything new is added as an unverified find. Runs after add_layers.py, before rate.py.

Inputs (made by fetch_lists.py): raw/gmaps/gmaps_lists.csv and raw/gmaps/earth_list3.tsv.
List owners' names and pin notes are not copied: notes can name people."""
import csv, json, math, os, pickle, re
from collections import Counter
from shapely.geometry import Point
from shapely.strtree import STRtree
from scipy.spatial import cKDTree

REGION = pickle.load(open("raw/region.pkl", "rb")); T = STRtree([c["poly"] for c in REGION])
def county(lat, lon):
    p = Point(lon, lat)
    for i in T.query(p):
        if REGION[i]["poly"].contains(p): return int(i)
    return None
K = math.cos(math.radians(40.3))
def xy(lat, lon): return (lon * 111.32 * K, lat * 110.57)

d = json.load(open("site/data/sites.json")); meta = d["meta"]; S = d["sites"]
CI = {k: i for i, (k, _) in enumerate(meta["cats"])}
if "list" not in CI:
    meta["cats"].append(["list", "Explorer list finds (unverified)"]); CI["list"] = len(meta["cats"]) - 1
SAB = meta["states"].index("abandoned"); CD_UNVERIFIED = meta["cond"].index("Condition not verified")

pins = []
if os.path.exists("raw/gmaps/gmaps_lists.csv"):
    for r in csv.DictReader(open("raw/gmaps/gmaps_lists.csv")):
        if r["lat"] in ("", "None"): continue
        pins.append(("Google Maps", r["name"], r["addr"], float(r["lat"]), float(r["lon"])))
if os.path.exists("raw/gmaps/earth_list3.tsv"):
    for r in csv.DictReader(open("raw/gmaps/earth_list3.tsv"), delimiter="\t"):
        pins.append(("Google Earth", r["name"], "", float(r["lat"]), float(r["lon"])))

# one record per spot: pins within 30 m of each other are the same place, whichever list they came from
seen = []; uniq = []
for p in pins:
    q = xy(p[3], p[4])
    if any((q[0] - a) ** 2 + (q[1] - b) ** 2 < 0.03 ** 2 for a, b in seen): continue
    seen.append(q); uniq.append(p)

COORD = re.compile(r"^(dropped pin|[-\d.,\s]+|\d+°.*|[0-9A-Z]{4}\+[0-9A-Z]{2,3}.*)$", re.I)
ADDR = re.compile(r"^\d+[A-Z]?\s", re.I)
GUESS = [(r"school|elementary|academy", "school"), (r"\bcamp\b|ymca", "camp"), (r"hospital|sanatorium|letchworth|asylum|dorothea dix", "hospital"),
         (r"church|chapel", "church"), (r"station|railroad|tunnel|viaduct|lightship", "transport"), (r"hotel|inn\b|motel|resort|conference center", "business"),
         (r"office complex|corporate|ibm\b", "campus"), (r"fort\b|nike|army|naval", "military"), (r"factory|manufactur|mill\b|works\b", "industry")]
tree = cKDTree([xy(x["a"], x["o"]) for x in S])
vap = json.load(open("site/data/vap.json")) if os.path.exists("site/data/vap.json") else {"rows": []}
vtree = cKDTree([xy(r[0], r[1]) for r in vap["rows"]]) if vap["rows"] else None
n = Counter()
for src, nm, addr, lat, lon in uniq:
    k = county(lat, lon)
    if k is None: n["outside the map region (kept for the Northeast build)"] += 1; continue
    q = xy(lat, lon)
    near = tree.query_ball_point(q, 0.12)
    invap = bool(vtree is not None and vtree.query_ball_point(q, 0.06))
    note = "Also pinned in a shared explorer list (" + src + ")" + ("; also a VAP listed property" if invap else "")
    if near:
        j = min(near, key=lambda j: (tree.data[j][0] - q[0]) ** 2 + (tree.data[j][1] - q[1]) ** 2)
        S[j].setdefault("x", {})["Explorer lists"] = note; n["matched a place already on the map"] += 1; continue
    named = nm and not COORD.match(nm.strip()) and not ADDR.match(nm.strip()) and nm.strip() != (addr or "").split(",")[0]
    cat = "list"
    for pat, c in GUESS:
        if named and re.search(pat, nm, re.I) and c in CI: cat = c; break
    a = addr if addr and not COORD.match(addr) else ""
    x = {"Listed in": f"A shared explorer list ({src}). Explorers saved this spot as abandoned; it has not been checked against records.",
         "Address": a or None, "VAP": "Also a VAP listed property (municipal vacant or abandoned list)" if invap else None,
         "Pin name": "The name comes from Google's nearest mapped place, which may be a neighbour rather than the abandoned building." if named else None,
         "Check": "Many pins are private homes or still-active sites. Look at current satellite and street imagery, and the tax record, before treating it as abandoned."}
    S.append({"i": f"lst{round(lat*1e5)}_{round(lon*1e5)}", "a": round(lat, 5), "o": round(lon, 5), "c": CI[cat], "s": SAB, "cd": CD_UNVERIFIED, "lp": 0,
              "l": "Saved as abandoned in a shared explorer list", "n": nm.strip() if named else (a.split(",")[0] if a else "Unnamed spot on an explorer list"),
              "k": k, "x": {kk: vv for kk, vv in x.items() if vv}, "src": ""})
    n["added as " + cat] += 1
print("explorer lists:", len(pins), "pins,", len(uniq), "distinct spots;", dict(n))
json.dump(d, open("site/data/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
