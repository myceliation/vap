"""Add a refuge rating to each site: water, cover and isolation, supply distance, shelter, hazards.
Theoretical scoring from OpenStreetMap context; writes r (tier), rs (0-100) and rf (factors) into sites.json."""
import json, glob, math, pickle, sys, os
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import Point, Polygon, LineString
from shapely.strtree import STRtree
sys.path.insert(0, os.path.dirname(__file__))
from geo import rel_polygon

K = math.cos(math.radians(40.3))
def xy(lat, lon): return (lon * 111.32 * K, lat * 110.57)  # km

def uniq(pattern):
    d = {}
    for f in glob.glob(pattern):
        for e in json.load(open(f))["elements"]:
            d[(e["type"], e["id"])] = e
    return list(d.values())

# ---- fresh water: stream/river/canal vertices resampled to <=150 m
wp, wn = [], []
for e in uniq("raw/r/streams_*.json"):
    g = e.get("geometry") or []
    name = e.get("tags", {}).get("name", "")
    kind = e.get("tags", {}).get("waterway", "stream")
    prev = None
    for p in g:
        if not p: continue
        c = xy(p["lat"], p["lon"])
        if prev is not None:
            dx, dy = c[0] - prev[0], c[1] - prev[1]
            n = int(math.hypot(dx, dy) / 0.15)
            for k in range(1, n):
                wp.append((prev[0] + dx * k / (n), prev[1] + dy * k / (n))); wn.append((name, kind))
        wp.append(c); wn.append((name, kind)); prev = c
print("water samples", len(wp))
WT = cKDTree(np.array(wp))
# lakes and reservoirs from the basemap (polygons, simplified)
from polyencode import load as _pload
base = _pload("site/data/base.json")
lakes = [Polygon([(xy(a, o)) for a, o in p[0]]) for p in base["water"] if len(p[0]) > 3]
lakes = [l.buffer(0) for l in lakes]
LT = STRtree(lakes)
# springs
sp = [(xy(e["lat"], e["lon"]), e.get("tags", {}).get("name", "")) for e in uniq("raw/r/springs_*.json")]
ST = cKDTree(np.array([s[0] for s in sp]))
# coast
cl = []
for e in uniq("raw/b/coast_*.json") + uniq("raw/b/coastfull_*.json"):
    g = [xy(p["lat"], p["lon"]) for p in e.get("geometry", []) if p]
    if len(g) > 1: cl.append(LineString(g))
CT = STRtree(cl)

# ---- towns
pl = []
for e in uniq("raw/r/places_*.json"):
    t = e.get("tags", {})
    try: pop = int(str(t.get("population", "0")).replace(",", "").split(".")[0] or 0)
    except ValueError: pop = 0
    pl.append((xy(e["lat"], e["lon"]), t.get("name", ""), t.get("place"), pop))
PT = cKDTree(np.array([p[0] for p in pl]))
nb = []
for e in uniq("raw/r/nbhd_*.json"):
    nb.append((xy(e["lat"], e["lon"]), 0.25 if e.get("tags", {}).get("place") == "hamlet" else 1.0))
NT = cKDTree(np.array([n[0] for n in nb])); NW = np.array([n[1] for n in nb])
print("neighbourhoods and hamlets", len(nb))
big = [p for p in pl if p[3] >= 100000 or (p[2] == "city" and p[3] == 0)]
BT = cKDTree(np.array([p[0] for p in big]))
print("places", len(pl), "cities", len(big))

# ---- protected land (unsimplified, named)
parks = []
for e in uniq("raw/b/parks_*.json"):
    t = e.get("tags", {})
    try:
        if e["type"] == "relation": p = rel_polygon(e)
        else:
            g = [(q["lon"], q["lat"]) for q in e.get("geometry", []) if q]
            p = Polygon(g).buffer(0) if len(g) > 3 and g[0] == g[-1] else None
    except Exception: p = None
    if p is None or p.is_empty or p.area < 2e-5: continue
    parks.append((p, t.get("name", ""), t.get("protection_title", "") or t.get("leisure", "") or t.get("boundary", "")))
PK = STRtree([p[0] for p in parks])
print("protected areas", len(parks))

KC = json.load(open("raw/haz/kcsl_pts.json"))
KT = cKDTree(np.array([xy(k[0], k[1]) for k in KC]))
data = json.load(open("site/data/sites.json"))
S = data["sites"]; cats = [c[0] for c in data["meta"]["cats"]]; states = data["meta"]["states"]
CONDS = data["meta"]["cond"]   # reuse_check.py conditions: an open listing at the spot rates like "Active", no building outline like "Partly demolished"
CDMAP = {i: (4 if c.startswith(("Open business listed", "Same name listed")) else 2 if c.startswith("No building outline") else i) for i, c in enumerate(CONDS)}
SP = cKDTree(np.array([xy(s["a"], s["o"]) for s in S]))

def lerp(v, pts):
    """piecewise-linear score from [(x,score),...] sorted by x"""
    if v <= pts[0][0]: return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if v <= x1: return y0 + (y1 - y0) * (v - x0) / (x1 - x0)
    return pts[-1][1]

SHELTER_WORDS = [  # label keywords -> shelter value
    (("campground", "camp", "cabin", "chalet", "shelter", "hut", "lodge", "resort", "motel", "hotel", "guest house", "hostel", "ski"), 0.95),
    (("farm", "barn", "house", "residential", "church", "chapel", "school", "station", "mill", "fire station", "post office", "library", "college", "hospital", "prison"), 0.75),
    (("bunker", "fort", "battery"), 0.65),
]
HAZ_WORDS = {
    "mine": "open shafts or adits", "shaft": "open shafts or adits", "adit": "open shafts or adits", "quarry": "quarry walls and water",
    "landfill": "landfill gas and waste", "tank": "possible chemical contamination", "storage tank": "possible chemical contamination", "plant": "possible industrial contamination",
    "generator": "possible industrial contamination", "works": "possible industrial contamination", "chimney": "unstable masonry", "silo": "unstable structure",
    "nike": "possible fuel and missile-site contamination", "military": "unexploded ordnance or contamination",
}

CORE = {"New York County", "Kings County", "Queens County", "Bronx County", "Richmond County", "Philadelphia County", "Hudson County"}
out_counts = [0, 0, 0, 0, 0]
for i, s in enumerate(S):
    lat, lon = s["a"], s["o"]; P = xy(lat, lon); pt = Point(P)
    cat = cats[s["c"]]; st = states[s["s"]]; note = (s.get("x") or {}).get("Notes", ""); lab = (s.get("l", "") + " " + s.get("n", "") + " " + note).lower(); cd = CDMAP.get(s.get("cd", 0), s.get("cd", 0))
    f = {}
    # water
    dw, iw = WT.query(P); dl = min((lakes[j].distance(pt) for j in LT.query(pt.buffer(3))), default=99)
    ds, isp = ST.query(P)
    dwat = min(dw, dl, ds)
    if dwat == ds: wname = sp[isp][1] or "spring"
    elif dwat == dl: wname = "lake or reservoir"
    else: wname = wn[iw][0] or wn[iw][1]
    water = lerp(dwat, [(0.15, 1), (0.5, 0.85), (1, 0.6), (2, 0.3), (3.5, 0)])
    if s.get("water"): water = max(water, 0.95)
    f["w"] = [round(dwat, 2), wname]
    # coast / surge
    dc = min((cl[j].distance(pt) for j in CT.query(pt.buffer(2))), default=9)
    # towns
    dt, it = PT.query(P); tname = pl[it][1]
    supply = lerp(dt, [(0.5, 0.1), (1.5, 0.35), (3, 0.8), (5, 1), (12, 1), (20, 0.65), (35, 0.35)])
    f["t"] = [round(dt, 1), tname]
    db, ib = BT.query(P); f["c"] = [round(db), big[ib][1]]
    ntown5 = len(PT.query_ball_point(P, 5)); nsite1 = len(SP.query_ball_point(P, 1)) - 1
    nnb3 = float(NW[NT.query_ball_point(P, 3)].sum()) if True else 0
    iso_city = lerp(db, [(5, 0), (12, 0.3), (25, 0.75), (40, 1)])
    dens = ntown5 + nsite1 / 3 + nnb3 / 2
    iso_local = lerp(dens, [(1, 1), (3, 0.75), (6, 0.4), (12, 0.1), (20, 0)])
    f["d"] = round(dens, 1)
    # protected land
    park = ""; dpark = 9
    for j in PK.query(Point(lon, lat).buffer(0.02)):
        d = parks[j][0].distance(Point(lon, lat)) * 111.32 * K
        if d < dpark: dpark, park = d, parks[j][1]
    cover = lerp(dpark, [(0, 1), (0.5, 0.75), (1.5, 0.45), (4, 0.15)])
    if park: f["p"] = [round(dpark, 1), park]
    isolation = 0.45 * iso_city + 0.55 * iso_local
    wild = 0.55 * isolation + 0.45 * cover
    # shelter
    shelter = {"business": 0.45, "building": 0.75, "ruins": 0.45, "institution": 0.75, "industry": 0.3,
               "transport": 0.5, "recreation": 0.7, "military": 0.6, "lost": 0.35, "youth": 0.85, "campus": 0.7, "preserve": 0.3, "camp": 0.8, "closedbiz": 0.45, "brownfield": 0.25, "mine": 0.35, "power": 0.4, "hospital": 0.8, "school": 0.75, "church": 0.7, "civic": 0.7, "amuse": 0.6, "farm": 0.65, "house": 0.8, "cemetery": 0.1, "orchard": 0.15}.get(cat, 0.5)
    for words, v in SHELTER_WORDS:
        if any(w in lab for w in words): shelter = max(shelter, v); break
    if st == "ruins" or "ruin" in lab: shelter = min(shelter, 0.45)
    if st == "documented" and not s.get("cur") and cat != "preserve": shelter = min(shelter, 0.5)  # may be demolished
    if st == "brownfield": shelter = 0.1
    if cd == 5: shelter = 0.1
    elif cd == 2: shelter = min(shelter, 0.5)
    if s.get("A") and s["A"] > 2 and cat not in ("industry",): shelter = min(1, shelter + 0.05)
    # hazards
    hz = []
    if st == "brownfield": hz.append("brownfield: likely soil or groundwater contamination")
    import re as _re
    lab2 = (s.get("l", "") + " " + s.get("n", "")).lower()
    for w, h in HAZ_WORDS.items():
        if (_re.search(r"\b" + w + r"s?\b", lab2) or (w in ("mine", "landfill") and _re.search(r"\b" + w + r"s?\b", note.lower()))) and h not in hz:
            if w in ("works", "plant", "generator") and cat not in ("industry",): continue
            hz.append(h)
    if cat == "industry" and not hz: hz.append("industrial residue possible")
    if park and any(w in park.lower() for w in ("landfill", "fresh kills", "freshkills", "meadowlands")) and dpark < 1: hz.append("former landfill ground nearby")
    if cat == "military" and "unexploded ordnance or contamination" not in hz and "possible fuel and missile-site contamination" not in hz: hz.append("unexploded ordnance or contamination")
    if dc < 0.6: hz.append("storm surge and flooding near the coast")
    dk, ik = KT.query(P)
    if dk < 0.12:
        kk = KC[ik]; sev = kk[4] in ("C2", "C3")
        hz.append(f"NJDEP Known Contaminated Site within {int(dk*1000)} m: {kk[2].title()} ({kk[3]}, remedial level {kk[4] or 'n/a'})" + (": complex contamination" if sev else ""))
    if "critical infrastructure" in lab: hz.append("NO ENTRY: critical infrastructure")
    if s.get("cur") and "contamination" in note.lower(): hz.append("documented contamination (see notes)")
    if "utility property" in lab: hz.append("NO ENTRY: utility property; entry without permission is a fourth-degree crime in NJ (2C:18-3)")
    if s.get("cur") and cat == "institution" and cd in (1, 2, 3): hz.append("asbestos, lead paint and mold likely")
    if cat == "preserve": hz.append("land trust rules usually allow daytime visits only")
    if st == "ruins" or cat == "ruins": hz.append("unstable masonry")
    if dwat > 3: hz.append("no fresh water within 3 km")
    severe = any(k in " ".join(hz) for k in ("contamination", "ordnance", "shafts", "landfill"))
    score = 0.30 * water + 0.30 * wild + 0.20 * supply + 0.20 * shelter
    score -= 0.06 * len([h for h in hz if "contamination" not in h and "ordnance" not in h and "shafts" not in h and "daytime" not in h])
    if any(h.startswith("NJDEP Known Contaminated") and "complex" not in h for h in hz): score -= 0.08
    if any("industrial" in h or "landfill" in h for h in hz): score -= 0.06
    if dens >= 12 or data["meta"]["counties"][s["k"]]["n"] in CORE: score = min(score, 0.53)
    if cd == 5: score = min(score, 0.53)  # demolished: open ground only
    if s.get("zipapprox"): score = min(score, 0.6); hz.append("location known only to ZIP code: rating is a rough guess")
    public = any(w in note.lower() for w in ("state park", "state forest", "wma", "nature preserve", "conservation fund", "county park", "public"))
    if cd == 4 and cat not in ("preserve", "camp") and not public: score = min(score, 0.53)  # occupied again  # dense urban fabric never rates above Marginal
    score = max(0, min(1, score))
    if severe: tier = 4
    elif score >= 0.68: tier = 0
    elif score >= 0.54: tier = 1
    elif score >= 0.40: tier = 2
    else: tier = 3
    s["r"] = tier; s["rs"] = round(score * 100)
    f["sub"] = [round(water * 100), round(wild * 100), round(supply * 100), round(shelter * 100)]
    if hz: f["h"] = hz
    s["rf"] = f
    out_counts[tier] += 1

data["meta"]["tiers"] = ["Strong", "Workable", "Marginal", "Poor", "Hazardous"]
# plain OSM orchards stay only when they lie inside protected land (parks, preserves, state forests): working farm orchards are not decay
keep = []
for s in data["sites"]:
    if s.pop("orc_cand", 0):
        p_ = (s.get("rf") or {}).get("p")
        if not p_ or p_[0] > 0.02: continue
        s["l"] = "Orchard on park or preserve land"; s.setdefault("x", {})["Protected land"] = p_[1]
    keep.append(s)
print("orchard candidates dropped (not on protected land)", len(data["sites"]) - len(keep)); data["sites"] = keep
json.dump(data, open("site/data/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
print("tiers", dict(zip(data["meta"]["tiers"], out_counts)))
top = sorted([s for s in S if s["r"] == 0], key=lambda s: -s["rs"])[:15]
for s in top: print(s["rs"], s.get("n") or s["l"], "|", s["l"], "|", s["rf"]["w"], s["rf"]["t"], s["rf"].get("p"))
