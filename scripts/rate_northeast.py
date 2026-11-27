"""Theoretical refuge rating for data/ne/places.json, using the same inputs and formulas as the
NJ-region Decay Atlas rater (atlas/scripts/rate.py):

  water   streams/rivers/canals sampled every 150 m along their full geometry, lake polygons, springs
  cover   protected-area polygons (distance to boundary, 0 inside) + isolation from towns and cities
  supply  distance to the nearest city/town/village
  shelter by category
  hazards mine openings, brownfields, military, FUDS within 500 m, NJDEP contaminated sites (NJ),
          storm surge (<0.6 km from coastline), no fresh water within 3.5 km

Inputs: compact tiles from fetch_ne.py + prep_ne.py in RAW (default ne_raw/), the Army Corps FUDS CSV
and the NJDEP Known Contaminated Sites JSON (paths via FUDS / KCSL env vars).
Output: data/ne/refuge.json aligned row-for-row with places.json. Residential records stay null.
"""
import csv, glob, gzip, json, math, os, pickle, re
from collections import Counter, defaultdict
import numpy as np
from scipy.spatial import cKDTree
from shapely import wkb
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
RAW = os.environ.get("RAW", os.path.join(ROOT, "ne_raw"))
FUDS = os.environ.get("FUDS", os.path.join(ROOT, "atlas_work/raw/haz/fuds_points.csv"))
KCSL = os.environ.get("KCSL", os.path.join(ROOT, "atlas_work/raw/haz/nj_kcsl.json"))
places = json.load(open(os.path.join(ROOT, "data/ne/places.json")))
F = {f: i for i, f in enumerate(places["fields"])}

def lerp(v, pts):
    if v <= pts[0][0]: return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if v <= x1: return y0 + (y1 - y0) * (v - x0) / (x1 - x0)
    return pts[-1][1]

def tile(kind, s, w):
    fn = os.path.join(RAW, f"{kind}_{s}_{w}.pkl.gz")
    if not os.path.exists(fn): return None
    with gzip.open(fn, "rb") as f: return pickle.load(f)

# ---------- settlements from every tile (global, so isolation is not cut off at tile edges)
K0 = math.cos(math.radians(43))
def g0(lat, lon): return (lon * 111.32 * K0, lat * 110.57)
towns, nbhd, seen = [], [], set()
for fn in glob.glob(os.path.join(RAW, "land_*.pkl.gz")):
    with gzip.open(fn, "rb") as f: d = pickle.load(f)
    for lat, lon, name, pl, pop in d["places"]:
        key = (round(lat, 5), round(lon, 5), pl)
        if key in seen: continue
        seen.add(key)
        if pl in ("city", "town", "village"): towns.append((lat, lon, name, pl, pop))
        else: nbhd.append((lat, lon, 0.25 if pl == "hamlet" else 1.0))
TT = cKDTree(np.array([g0(t[0], t[1]) for t in towns]))
big = [t for t in towns if t[4] >= 100000 or (t[3] == "city" and t[4] == 0)]
BT = cKDTree(np.array([g0(t[0], t[1]) for t in big]))
NT = cKDTree(np.array([g0(n[0], n[1]) for n in nbhd])); NW = np.array([n[2] for n in nbhd])
SP = cKDTree(np.array([g0(r[F["lat"]], r[F["lon"]]) for r in places["rows"]]))
print("towns", len(towns), "cities >=100k", len(big), "neighbourhoods/hamlets", len(nbhd), flush=True)

fuds = []
if os.path.exists(FUDS):
    for r in csv.DictReader(open(FUDS, encoding="utf-8-sig", errors="ignore")):
        try: fuds.append(g0(float(r["Latitude (dd)"]), float(r["Longitude (dd)"])))
        except Exception: pass
FT = cKDTree(np.array(fuds)) if fuds else None
kc = []
if os.path.exists(KCSL):
    for f in json.load(open(KCSL)):
        g = f.get("geometry")
        if g: kc.append((g0(g["y"], g["x"]), f["attributes"].get("REM_LEVEL") or ""))
KT = cKDTree(np.array([k[0] for k in kc])) if kc else None
print("FUDS", len(fuds), "NJ KCSL", len(kc), flush=True)

SHELTER = {"Mines & quarries": 0.2, "Ruins": 0.45, "Industrial & power": 0.3, "Military & Cold War": 0.6,
           "Rail & transport": 0.5, "Institutions": 0.75, "Leisure & lodging": 0.75, "Towers & masts": 0.1,
           "Ghost towns": 0.35, "Wrecks": 0.1, "Brownfields": 0.1, "Other buildings & sites": 0.6, "Closed businesses": 0.45}
RESIDENTIAL = re.compile(r"\b(house|houses|residential|apartment|apartments|home|homes|dwelling|detached|semidetached|terrace|bungalow|cabin)\b", re.I)
SEVERE = ("shafts", "contamination", "ordnance")
TIERS = ["Strong", "Workable", "Marginal", "Poor", "Hazardous"]
HAZ = []
def hid(h):
    if h not in HAZ: HAZ.append(h)
    return HAZ.index(h)

by_tile = defaultdict(list)
for i, r in enumerate(places["rows"]):
    by_tile[(int(r[F["lat"]] // 1), int(r[F["lon"]] // 1))].append(i)

out = [None] * len(places["rows"]); missing = []
for (s, w), idxs in sorted(by_tile.items()):
    Wd, Ld = tile("water", s, w), tile("land", s, w)
    if Wd is None or Ld is None: missing.append((s, w)); continue
    k = math.cos(math.radians(s + 0.5)); A = [111.32 * k, 0, 0, 110.57, 0, 0]  # lon/lat -> km
    def pr(lat, lon): return (lon * 111.32 * k, lat * 110.57)
    samples = []
    for _, a in Wd["ways"]:
        pts = np.column_stack((a[:, 1] * 111.32 * k, a[:, 0] * 110.57))
        for p0, p1 in zip(pts[:-1], pts[1:]):
            n = max(1, int(math.hypot(*(p1 - p0)) / 0.15))
            for j in range(n): samples.append(p0 + (p1 - p0) * j / n)
        samples.append(pts[-1])
    WT = cKDTree(np.array(samples)) if samples else None
    ST = cKDTree(np.array([pr(*sp) for sp in Wd["springs"]])) if Wd["springs"] else None
    lakes = [affine_transform(wkb.loads(b), A) for b in Wd["lakes"]]
    lakes = [l for l in lakes if l.area > 0.005]
    LT = STRtree(lakes) if lakes else None
    parks = [affine_transform(wkb.loads(b), A) for b, _ in Ld["parks"]]
    parks = [p for p in parks if p.area > 0.02]
    PK = STRtree(parks) if parks else None
    coast = [LineString(np.column_stack((a[:, 1] * 111.32 * k, a[:, 0] * 110.57))) for a in Ld["coast"]]
    CT = STRtree(coast) if coast else None
    for i in idxs:
        r = places["rows"][i]; lat, lon = r[F["lat"]], r[F["lon"]]
        cat = places["cats"][r[F["cat"]]]; kind = places["kinds"][r[F["kind"]]] or ""
        status = places["statuses"][r[F["status"]]]; name = r[F["name"]] or ""
        if RESIDENTIAL.search(kind) or (cat == "Other buildings & sites" and RESIDENTIAL.search(name)): continue
        P = pr(lat, lon); pt = Point(P); G = g0(lat, lon)
        dl = min((lakes[j].distance(pt) for j in LT.query(pt.buffer(3.5))), default=99) if LT else 99
        dw = min(WT.query(P)[0] if WT else 99, ST.query(P)[0] if ST else 99, dl)
        water = lerp(dw, [(0.15, 1), (0.5, 0.85), (1, 0.6), (2, 0.3), (3.5, 0)])
        supply = lerp(TT.query(G)[0], [(0.5, 0.1), (1.5, 0.35), (3, 0.8), (5, 1), (12, 1), (20, 0.65), (35, 0.35)])
        dens = len(TT.query_ball_point(G, 5)) + (len(SP.query_ball_point(G, 1)) - 1) / 3 + float(NW[NT.query_ball_point(G, 3)].sum()) / 2
        iso = 0.45 * lerp(BT.query(G)[0], [(5, 0), (12, 0.3), (25, 0.75), (40, 1)]) + 0.55 * lerp(dens, [(1, 1), (3, 0.75), (6, 0.4), (12, 0.1), (20, 0)])
        dpark = min((parks[j].distance(pt) for j in PK.query(pt.buffer(4))), default=9) if PK else 9
        wild = 0.55 * iso + 0.45 * lerp(dpark, [(0, 1), (0.5, 0.75), (1.5, 0.45), (4, 0.15)])
        shelter = SHELTER.get(cat, 0.5)
        hz = []; kk = (kind + " " + status).lower()
        if cat == "Mines & quarries" and re.search(r"adit|shaft|opening|portal|mine", kk): hz.append("open shafts or adits")
        if cat == "Brownfields": hz.append("brownfield: likely contamination")
        if cat == "Military & Cold War": hz.append("unexploded ordnance or contamination possible")
        if cat == "Towers & masts": hz.append("tower: fall hazard, no real shelter")
        if FT is not None and cat != "Military & Cold War" and FT.query(G)[0] < 0.5:
            hz.append("formerly used defense site within 500 m: possible ordnance or contamination")
        if KT is not None:
            dk, jk = KT.query(G)
            if dk < 0.12: hz.append("NJDEP Known Contaminated Site within 120 m" + (": complex contamination" if kc[jk][1] in ("C2", "C3") else ""))
        if CT is not None and min((coast[j].distance(pt) for j in CT.query(pt.buffer(0.6))), default=9) < 0.6:
            hz.append("storm surge and flooding near the coast")
        if r[F["guess"]] == 1: hz.append("existence is a guess from records")
        if dw > 3.5: hz.append("no fresh water within 3.5 km")
        severe = any(any(x in h for x in SEVERE) for h in hz)
        score = 0.30 * water + 0.30 * wild + 0.20 * supply + 0.20 * shelter
        score -= 0.06 * sum(1 for h in hz if not any(x in h for x in SEVERE))
        if any(h.startswith("NJDEP") and "complex" not in h for h in hz): score -= 0.08
        if dens >= 12: score = min(score, 0.53)
        score = max(0.0, min(1.0, score))
        tier = 4 if severe else 0 if score >= 0.68 else 1 if score >= 0.54 else 2 if score >= 0.40 else 3
        out[i] = [tier, round(score * 100), round(water * 100), round(wild * 100), round(supply * 100), round(shelter * 100), [hid(h) for h in hz]]
    print((s, w), len(idxs), "places;", len(samples), "water samples;", len(lakes), "lakes;", len(parks), "protected areas;", len(coast), "coast ways", flush=True)

json.dump({"tiers": TIERS, "hazards": HAZ, "rows": out}, open(os.path.join(ROOT, "data/ne/refuge.json"), "w"), separators=(",", ":"))
print("rated", sum(1 for x in out if x), "not rated", sum(1 for x in out if x is None), "tiles missing", len(missing), missing[:20])
print(Counter(TIERS[x[0]] for x in out if x))
