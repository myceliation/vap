"""Refuge rating for the Northeast regions, with the same formulas as rate.py (core region), fed from Overture Maps
instead of Overpass: water lines and areas, springs and the ocean edge (base/water), towns and neighborhoods with
population (divisions), and protected and park land (base/land_use). Rates every place in the given sites.json files
and fills in the nearest-water, nearest-town, nearest-city and protected-land details shown on the cards.

usage: python ne_rate.py ne/ny/site/data/sites.json ...   (needs ne/raw/rate_water.parquet, rate_div.parquet, rate_land.parquet)"""
import json, math, re, sys
import duckdb, numpy as np, shapely
from scipy.spatial import cKDTree
from shapely.strtree import STRtree
from shapely.geometry import Point

K = math.cos(math.radians(42))
def xy(lat, lon): return np.column_stack([np.asarray(lon, float) * 111.32 * K, np.asarray(lat, float) * 110.57])
FILES = sys.argv[1:]
DATA = [json.load(open(f)) for f in FILES]
ALL = [s for d in DATA for s in d["sites"]]
LAT = np.array([s["a"] for s in ALL]); LON = np.array([s["o"] for s in ALL])
# 0.1-degree cells within about 4 km of any place: only water near places is kept
cells = set()
for a, o in zip(np.floor(LAT * 10).astype(int), np.floor(LON * 10).astype(int)):
    for da in (-1, 0, 1):
        for do in (-1, 0, 1): cells.add((a + da, o + do))
def near(lat, lon):
    ka = np.floor(lat * 10).astype(int); ko = np.floor(lon * 10).astype(int)
    return np.fromiter(((a, o) in cells for a, o in zip(ka, ko)), bool, len(ka))
con = duckdb.connect()
# ---- water, springs, coast
wxy, wname, cxy = [], [], []
names = []; name_ix = {}
def nid(n):
    if n not in name_ix: name_ix[n] = len(names); names.append(n)
    return name_ix[n]
rel = con.execute("SELECT name, subtype, g FROM 'ne/raw/rate_water.parquet'")
LAKE = {"lake", "pond", "reservoir", "water"}
spr = []
while True:
    b = rel.fetchmany(200000)
    if not b: break
    g = shapely.from_wkb(np.array([r[2] for r in b], dtype=object))
    sub = np.array([r[1] for r in b]); nm = [r[0] or "" for r in b]
    is_pt = shapely.get_type_id(g) == 0
    for i in np.where(is_pt)[0]:
        c = shapely.get_coordinates(g[i])[0]; spr.append((c[1], c[0], nm[i] or "spring"))
    coast = (sub == "ocean") | (sub == "physical")
    lines = np.where(shapely.get_type_id(g) >= 3, shapely.boundary(g), g)  # areas: use their shoreline
    bad = (shapely.get_type_id(lines) != 0) & (shapely.get_num_coordinates(lines) < 2)
    lines = np.where(bad | shapely.is_missing(lines), None, lines)
    try: seg = shapely.segmentize(lines, 0.0015)
    except Exception:
        seg = np.empty(len(lines), dtype=object)
        for k_, ln in enumerate(lines):
            try: seg[k_] = shapely.segmentize(ln, 0.0015) if ln is not None else None
            except Exception: seg[k_] = None
    co, ix = shapely.get_coordinates(seg, return_index=True)
    keep = near(co[:, 1], co[:, 0])
    co, ix = co[keep], ix[keep]
    isc = coast[ix]
    cxy.append(co[isc])
    co, ix = co[~isc], ix[~isc]
    lab = np.array([nid(nm[i] or ("lake or reservoir" if sub[i] in LAKE else sub[i])) for i in range(len(b))], dtype=np.int32)
    wxy.append(co); wname.append(lab[ix])
W = np.vstack(wxy); WN = np.concatenate(wname); C = np.vstack(cxy) if cxy else np.zeros((0, 2))
WT = cKDTree(xy(W[:, 1], W[:, 0])); CT = cKDTree(xy(C[:, 1], C[:, 0])) if len(C) else None
ST = cKDTree(xy([s[0] for s in spr], [s[1] for s in spr])) if spr else None
print("water samples", len(W), "coast samples", len(C), "springs", len(spr), flush=True)
# ---- towns
D = con.execute("SELECT name, subtype, class, coalesce(population,0), lat, lon FROM 'ne/raw/rate_div.parquet' WHERE name IS NOT NULL").fetchall()
towns = [d for d in D if d[1] == "locality" and d[2] in ("city", "town", "village", None)]
PTt = cKDTree(xy([d[4] for d in towns], [d[5] for d in towns]))
nb = [d for d in D if d[1] in ("neighborhood", "microhood", "macrohood") or d[2] == "hamlet"]
NT = cKDTree(xy([d[4] for d in nb], [d[5] for d in nb])); NW = np.array([0.25 if d[2] == "hamlet" else 1.0 for d in nb])
big = [d for d in towns if d[3] >= 100000 or (d[2] == "city" and d[3] == 0)]
BT = cKDTree(xy([d[4] for d in big], [d[5] for d in big]))
print("towns", len(towns), "neighborhoods and hamlets", len(nb), "cities", len(big), flush=True)
# ---- protected land
L = con.execute("SELECT name, g FROM 'ne/raw/rate_land.parquet'").fetchall()
PG = shapely.from_wkb(np.array([r[1] for r in L], dtype=object)); PN = [r[0] or "" for r in L]
PK = STRtree(PG)
print("protected and park areas", len(PG), flush=True)

def lerp(v, pts):
    if v <= pts[0][0]: return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if v <= x1: return y0 + (y1 - y0) * (v - x0) / (x1 - x0)
    return pts[-1][1]
SHELTER_WORDS = [(("campground", "camp", "cabin", "chalet", "shelter", "hut", "lodge", "resort", "motel", "hotel", "guest house", "hostel", "ski"), 0.95),
                 (("farm", "barn", "house", "residential", "church", "chapel", "school", "station", "mill", "fire station", "post office", "library", "college", "hospital", "prison"), 0.75),
                 (("bunker", "fort", "battery"), 0.65)]
HAZ_WORDS = {"mine": "open shafts or adits", "shaft": "open shafts or adits", "adit": "open shafts or adits", "quarry": "quarry walls and water",
             "landfill": "landfill gas and waste", "tank": "possible chemical contamination", "plant": "possible industrial contamination",
             "generator": "possible industrial contamination", "works": "possible industrial contamination", "chimney": "unstable masonry", "silo": "unstable structure",
             "nike": "possible fuel and missile-site contamination", "military": "unexploded ordnance or contamination"}
SHELTER = {"business": 0.45, "building": 0.75, "ruins": 0.45, "institution": 0.75, "industry": 0.3, "transport": 0.5, "recreation": 0.7, "military": 0.6, "lost": 0.35,
           "youth": 0.85, "campus": 0.7, "preserve": 0.3, "camp": 0.8, "closedbiz": 0.45, "brownfield": 0.25, "mine": 0.35, "power": 0.4, "hospital": 0.8, "school": 0.75,
           "church": 0.7, "civic": 0.7, "amuse": 0.6, "farm": 0.65, "house": 0.8, "cemetery": 0.1, "orchard": 0.15, "contam": 0.1, "landfill": 0.05, "water": 0.3,
           "garden": 0.3, "ski": 0.8, "oddity": 0.3, "list": 0.6, "public": 0.7, "mansion": 0.85}
P = xy(LAT, LON); SP = cKDTree(P)
dw, iw = WT.query(P); ds, isp = ST.query(P) if ST else (np.full(len(P), 99.0), None)
dc = CT.query(P)[0] if CT else np.full(len(P), 99.0)
dt, it = PTt.query(P); db, ib = BT.query(P)
FUDS = np.array([[s["a"], s["o"]] for s in ALL if s["i"].startswith("fuds")])
FT = cKDTree(xy(FUDS[:, 0], FUDS[:, 1])) if len(FUDS) else None
cats = [c[0] for c in DATA[0]["meta"]["cats"]]; states = DATA[0]["meta"]["states"]  # every region uses the core lists
CONDS = DATA[0]["meta"]["cond"]   # reuse_check.py conditions: an open listing at the spot rates like "Active", no building outline like "Partly demolished"
CDMAP = {i: (4 if c.startswith(("Open business listed", "Same name listed")) else 2 if c.startswith("No building outline") else i) for i, c in enumerate(CONDS)}
for n_, s in enumerate(ALL):
    cat = cats[s["c"]]; st = states[s["s"]]; note = " ".join(str(v) for v in (s.get("x") or {}).values()).lower()
    lab = (s.get("l", "") + " " + s.get("n", "")).lower(); cd = CDMAP.get(s.get("cd", 0), s.get("cd", 0)); f = {}
    dwat = min(dw[n_], ds[n_]); wname = (spr[isp[n_]][2] if ST is not None and dwat == ds[n_] else names[WN[iw[n_]]])
    water = lerp(dwat, [(0.15, 1), (0.5, 0.85), (1, 0.6), (2, 0.3), (3.5, 0)])
    f["w"] = [round(float(dwat), 2), wname]
    supply = lerp(dt[n_], [(0.5, 0.1), (1.5, 0.35), (3, 0.8), (5, 1), (12, 1), (20, 0.65), (35, 0.35)])
    f["t"] = [round(float(dt[n_]), 1), towns[it[n_]][0]]; f["c"] = [round(float(db[n_])), big[ib[n_]][0]]
    ntown5 = len(PTt.query_ball_point(P[n_], 5)); nsite1 = len(SP.query_ball_point(P[n_], 1)) - 1
    nnb3 = float(NW[NT.query_ball_point(P[n_], 3)].sum())
    iso_city = lerp(db[n_], [(5, 0), (12, 0.3), (25, 0.75), (40, 1)])
    dens = ntown5 + nsite1 / 3 + nnb3 / 2
    iso_local = lerp(dens, [(1, 1), (3, 0.75), (6, 0.4), (12, 0.1), (20, 0)]); f["d"] = round(dens, 1)
    pt = Point(s["o"], s["a"]); park = ""; dpark = 9
    for j in PK.query(pt.buffer(0.05)):
        dd = PG[j].distance(pt) * 111.32 * K
        if dd < dpark: dpark, park = dd, PN[j] or "unnamed protected land"
    cover = lerp(dpark, [(0, 1), (0.5, 0.75), (1.5, 0.45), (4, 0.15)])
    if dpark < 9: f["p"] = [round(dpark, 1), park]
    wild = 0.55 * (0.45 * iso_city + 0.55 * iso_local) + 0.45 * cover
    shelter = SHELTER.get(cat, 0.5)
    for words, v in SHELTER_WORDS:
        if any(w in lab for w in words): shelter = max(shelter, v); break
    if st == "ruins" or "ruin" in lab: shelter = min(shelter, 0.45)
    if st == "documented" and cat not in ("preserve",): shelter = min(shelter, 0.5)
    if st == "brownfield": shelter = 0.1
    if cd == 5: shelter = 0.1
    elif cd == 2: shelter = min(shelter, 0.5)
    hz = []
    if st == "brownfield" or cat == "brownfield": hz.append("brownfield: likely soil or groundwater contamination")
    if cat == "contam": hz.append("listed contaminated site")
    for w, h in HAZ_WORDS.items():
        if re.search(r"\b" + w + r"s?\b", lab) and h not in hz:
            if w in ("works", "plant", "generator") and cat not in ("industry", "power"): continue
            hz.append(h)
    if cat == "mine" and "open shafts or adits" not in hz: hz.append("open shafts or adits")
    if cat == "industry" and not hz: hz.append("industrial residue possible")
    if cat == "military" and not any("ordnance" in h or "missile" in h for h in hz): hz.append("unexploded ordnance or contamination")
    if FT is not None and not s["i"].startswith("fuds") and len(FT.query_ball_point(P[n_], 0.5)):
        hz.append("formerly used defense site within 500 m: possible ordnance or contamination")
    if dc[n_] < 0.6: hz.append("storm surge and flooding near the coast")
    if st == "ruins" or cat == "ruins": hz.append("unstable masonry")
    if dwat > 3: hz.append("no fresh water within 3 km")
    severe = any(k in " ".join(hz) for k in ("contamination", "ordnance", "shafts", "landfill", "contaminated"))
    score = 0.30 * water + 0.30 * wild + 0.20 * supply + 0.20 * shelter
    score -= 0.06 * len([h for h in hz if not any(k in h for k in ("contamination", "ordnance", "shafts", "contaminated"))])
    if any("industrial" in h or "landfill" in h for h in hz): score -= 0.06
    if dens >= 12: score = min(score, 0.53)
    if cd == 5: score = min(score, 0.53)
    if s.get("lp", 0) >= 1: score = min(score, 0.6); hz.append("location is approximate: rating is a rough guess")
    score = max(0, min(1, score))
    tier = 4 if severe else 0 if score >= 0.68 else 1 if score >= 0.54 else 2 if score >= 0.40 else 3
    s["r"] = tier; s["rs"] = round(score * 100)
    f["sub"] = [round(water * 100), round(wild * 100), round(supply * 100), round(shelter * 100)]
    if hz: f["h"] = hz
    s["rf"] = f
for fn, d in zip(FILES, DATA):
    json.dump(d, open(fn, "w"), separators=(",", ":"), ensure_ascii=False)
    from collections import Counter
    print(fn, dict(sorted(Counter(d["meta"]["tiers"][s["r"]] for s in d["sites"]).items())))
