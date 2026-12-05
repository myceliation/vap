"""Add campgrounds (with EPA water-system matches), former camps from deactivated water systems,
Army Corps FUDS former defense sites, and write NJDEP Known Contaminated Sites for the rater.
Runs after add_extra.py, before rate.py."""
import collections, csv, glob, json, math, re, pickle, sys, os, subprocess, time, urllib.parse
def FSQ_SRC(base):  # Overture closed places, plus Foursquare's (fetch_fsq_closed.py) when present
    import os
    fs = [base] + (["raw/fsq/closed.parquet"] if os.path.exists("raw/fsq/closed.parquet") else [])
    return "[" + ",".join("'" + f + "'" for f in fs) + "]"

from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__))
from shapely.geometry import Point
from shapely.strtree import STRtree
import numpy as np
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
for k, l in (("camp", "Campgrounds and camps"), ("closedbiz", "Closed business listings")):
    if k not in [c[0] for c in meta["cats"]]: meta["cats"].append([k, l])
CI = {k: i for i, (k, _) in enumerate(meta["cats"])}
SDOC = meta["states"].index("documented")

# ---------- ZIP centroids
Z = {}
for r in csv.reader(open("raw/zcta/2024_Gaz_zcta_national.txt"), delimiter="\t"):
    if r[0] == "GEOID": continue
    Z[r[0]] = (float(r[5]), float(r[6].strip()))

STOP = set("CAMP CAMPGROUND CAMPGROUNDS CAMPSITE THE INC LLC AT OF AND RESORT PARK FAMILY RV NJ NY PA WELL WATER SYSTEM #1 #2 1 2 3".split())
def toks(s):
    s = re.sub(r"\(.*?\)|#\s*\d+|-\s*\w+ \d+$", " ", (s or "").upper())
    return {t for t in re.findall(r"[A-Z0-9']+", s) if t not in STOP and len(t) > 1}
CAMPRE = re.compile(r"\bCAMP(S|GROUND|GROUNDS|SITE)?\b|CAMPGROUND|SCOUT|YMCA|YWCA|4-H|\bCYO\b|BIBLE CONF|RETREAT|COUNCIL", re.I)
RESORTRE = re.compile(r"RESORT|HOTEL|LODGE|COUNTRY CLUB|BUNGALOW", re.I)

def load(pattern):
    rows = []
    for f in glob.glob(pattern):
        for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")): rows.append(r)
    return rows
active = load("raw/sdwis/*_TNCWS.csv")
inactive = load("raw/sdwis/*_TNCWS_inactive.csv")

# ---------- OSM campgrounds
osm = {}
for f in glob.glob("raw/cg/*.json"):
    for e in json.load(open(f))["elements"]:
        osm[(e["type"], e["id"])] = e
existing_ids = {s["i"] for s in S}
camps = []
for (ty, i), e in osm.items():
    t = e.get("tags", {}); c = e.get("center") or {"lat": e.get("lat"), "lon": e.get("lon")}
    if c["lat"] is None: continue
    sid = ty[0] + str(i)
    if sid in existing_ids: continue
    k = county(c["lat"], c["lon"])
    if k is None: continue
    former = any(re.match(r"(disused|abandoned|was):", kk) for kk in t)
    kind = t.get("tourism") or t.get("leisure") or next((v for kk, v in t.items() if re.match(r"(disused|abandoned|was):", kk)), "camp")
    lab = {"camp_site": "Campground", "caravan_site": "RV park", "summer_camp": "Summer camp"}.get(kind, "Camp")
    if former: lab = "Former " + lab.lower()
    x = {}
    if t.get("operator"): x["Operator"] = t["operator"]
    if t.get("access"): x["Access"] = t["access"]
    if t.get("fee"): x["Fee"] = t["fee"]
    if t.get("drinking_water"): x["Drinking water (mapped)"] = t["drinking_water"]
    if t.get("backcountry") == "yes" or t.get("camp_site") in ("basic", "backcountry"): x["Type"] = "basic or backcountry site"
    camps.append({"i": sid, "a": round(c["lat"], 5), "o": round(c["lon"], 5), "c": CI["camp"], "s": SDOC if not former else meta["states"].index("disused"),
                  "l": lab, "n": t.get("name") or lab, "k": k, "cd": 0 if former else 4, "x": x, "_t": toks(t.get("name", "")),
                  "_dw": t.get("drinking_water") == "yes"})
print("OSM camps", len(camps))

# ---------- match active water systems to OSM camps (name tokens + within 30 km of ZIP centroid)
CT = cKDTree(np.array([xy(c["a"], c["o"]) for c in camps])) if camps else None
matched = 0
for r in active:
    nm = r.get("pws_name") or ""
    if not (CAMPRE.search(nm) or RESORTRE.search(nm)): continue
    z = (r.get("zip_code") or "")[:5]
    if z not in Z: continue
    tk = toks(nm)
    if not tk: continue
    best = None
    for j in CT.query_ball_point(xy(*Z[z]), 30):
        ct = camps[j]["_t"]
        if not ct: continue
        sc = len(tk & ct) / max(1, min(len(tk), len(ct)))
        if sc >= 0.67 and (best is None or sc > best[0]): best = (sc, j)
    if best:
        c = camps[best[1]]
        c["x"]["Public water system (EPA)"] = f"{nm.title()} ({r['pwsid']}), {('groundwater' if (r.get('gw_sw_code') or '').startswith('G') else 'surface water' if r.get('gw_sw_code') else 'source not stated')}"
        c["_ws"] = True; matched += 1
print("active water systems matched to camps", matched)

# ---------- former camps/resorts from deactivated water systems
STOP2 = STOP | {"T/A", "TA"}
def stem(nm): return " ".join(sorted(t for t in toks(re.sub(r"^(T/A|TA)\s+", "", nm or "", flags=re.I)) if t not in STOP2))
pcache = json.load(open("raw/geocache_pws.json")) if os.path.exists("raw/geocache_pws.json") else {}
known = {}
for x in S + camps:
    st_ = stem(x.get("n", ""))
    if st_: known.setdefault(st_, []).append(x)
groups = defaultdict(list)
for f in glob.glob("raw/sdwis/*_TNCWS_inactive.csv"):
    stc = os.path.basename(f)[:2]
    for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
        nm = r.get("pws_name") or ""
        if not (CAMPRE.search(nm) or RESORTRE.search(nm)): continue
        base = re.sub(r"^(T/A|TA)\s+", "", re.sub(r"\s*(\(.*?\)|#\s*\d+|-\s*#?\d+|WELL\s*#?\d+|- .*)$", "", nm.upper())).strip()
        groups[(base, (r.get("city_name") or "").strip(), stc)].append(r)
former = []; attached = 0; named = 0
activenames = {stem(r.get("pws_name")) for r in active}
for (base, city, stc), rs in groups.items():
    if stem(base) in activenames: continue
    yrs = sorted({(r.get("pws_deactivation_date") or "")[:4] for r in rs if r.get("pws_deactivation_date")})
    ev = "EPA water system deactivated" + (f" ({', '.join(yrs)})" if yrs else "") + ": " + ", ".join(r["pwsid"] for r in rs[:6])
    hits = known.get(stem(base))
    if not hits:
        z0 = (rs[0].get("zip_code") or "")[:5]
        words = [t for t in re.findall(r"[A-Z0-9']+", base) if t not in STOP2 and len(t) > 2]
        if len(base) >= 26 and len(words) > 1: words = words[:-1]   # EPA cuts names at 30 characters
        if words and z0 in Z:
            zl, zo = Z[z0]; ws = set(words)
            rr = 1.0 if len(ws) >= 3 else 0.3   # three distinctive words: allow a distant mailing address
            hits = [h for h in S + camps if abs(h["a"] - zl) < rr and abs(h["o"] - zo) < rr * 1.3 and ws <= toks(h.get("n", ""))
                    and (len(ws) > 1 or CAMPRE.search(h.get("n", "")) or RESORTRE.search(h.get("n", "")))]
    if hits:  # same-named site already mapped: attach the evidence there instead of adding a vague point
        for h in hits:
            xx = h.setdefault("x", {}); old = xx.get("EPA water system")
            xx["EPA water system"] = ev if not old or ev in old else old + "; " + ev
        attached += 1; continue
    hit = pcache.get(f"{base}|{city}|{stc}")
    is_camp = bool(CAMPRE.search(base))
    if hit:
        lat, lon = hit[0], hit[1]; lp = 0; loc = f"Located by name match: {hit[2]}"; named += 1
    else:
        z = (rs[0].get("zip_code") or "")[:5]
        if z not in Z: continue
        lat, lon = Z[z]
        import hashlib
        h = int(hashlib.md5((base + z).encode()).hexdigest()[:8], 16)
        ang = (h % 360) * math.pi / 180; rad = 0.002 + (h >> 9) % 40 / 10000.0
        lat, lon = lat + rad * math.sin(ang), lon + rad * math.cos(ang) / K
        lp = 2; loc = f"ZIP {z} only (often the owner's mailing address, not the site)"
    k = county(lat, lon)
    if k is None: continue
    former.append({"i": "pws" + rs[0]["pwsid"], "a": round(lat, 5), "o": round(lon, 5), "c": CI["camp"] if is_camp else CI["recreation"],
                   "s": SDOC, "l": "Camp: own EPA water system closed" if is_camp else "Resort, hotel or club: own EPA water system closed",
                   "n": base.title(), "k": k, "cd": 6, "lp": lp, "x": {"Evidence": ev, "Location": loc, "Meaning": "The site stopped running its own public water system. It may have closed, or it may have switched to town water and still operate."},
                   "src": "https://echo.epa.gov/tools/data-downloads/sdwa-download-summary", "zipapprox": 1 if lp == 2 else 0})
print("EPA former camps/resorts: attached to existing", attached, "| placed by name", named, "| ZIP-level", sum(1 for f in former if f["lp"] == 2))

# ---------- NJ Scout Museum camp lists (town-level)
mus = json.load(open("raw/scoutmuseum/parsed.json")); tg = json.load(open("raw/geocache_towns.json"))
FIXT = {"Colesville/Hackettstown, NJ": "Hackettstown, NJ", "Middleville/Swartswood, NJ": "Swartswood, NJ", "Lidell Pond, Mendham, NJ": "Mendham, NJ",
        "Schooley's Mountain, Hackettstown, NJ": "Hackettstown, NJ", "Wanaque River Near Midvale, NJ": "Wanaque, NJ", "Sussex County, NJ/Milford, PA": "Milford, PA"}
KANA = (41.2347, -74.1229)
def tclean(t):
    t = re.sub(r"\(.*?\)", "", t).replace("?", "").strip().strip(",")
    if re.search(r"Kana\w*wa\w* Lakes?|Enchwahke", t, re.I): return "KANA"
    return FIXT.get(t, t)
museum = []; mattached = 0
by = defaultdict(list)
for kind, rows in (("Boy Scout", mus["bsa"]), ("Girl Scout", mus["gs"])):
    for r in rows:
        nm = r["name"].strip()
        if not nm or len(nm) < 5 or nm.lower() in ("scout", "reservation", "scout camp", "day camp", "council boy", "boy scoutcamp", "boy scoutcamp?"): continue
        by[(kind, nm, tclean(r.get("town", "")))].append(r)
for (kind, nm, town), rs in by.items():
    if not town: continue
    ll = KANA if town == "KANA" else (tg.get(town) or [None])[:2] if tg.get(town) else None
    if not ll: continue
    years = sorted({(r.get("start") or "").strip() for r in rs} - {""}); stops = sorted({(r.get("stop") or "").strip() for r in rs} - {""})
    active_ = any(s_.lower() in ("present", "active") for s_ in stops)
    dated = bool(stops)
    comment = "; ".join(sorted({r.get("comment", "") for r in rs} - {""}))
    cn = ", ".join(r.get("council", "") for r in rs if r.get("council"))[:120]
    ev = f"NJ Scout Museum {kind} camp list" + (f": {cn} council" if cn else "") + (f"; years {'/'.join(years)}–{'/'.join(stops)}" if years or stops else "") + (f"; {comment}" if comment else "")
    tn = toks(nm) - {"SCOUT", "SCOUTS", "BOY", "GIRL", "RESERVATION", "DAY", "COUNCIL"}
    hits = [h for h in known.get(stem(nm), []) if abs(h["a"] - ll[0]) < 0.4 and abs(h["o"] - ll[1]) < 0.5]
    if not hits and tn:
        hits = [h for h in S + camps if abs(h["a"] - ll[0]) < 0.12 and abs(h["o"] - ll[1]) < 0.15 and tn <= toks(h.get("n", ""))]
    if hits:
        for h in hits: h.setdefault("x", {})["NJ Scout Museum"] = ev
        mattached += 1; continue
    import hashlib
    h = int(hashlib.md5((nm + town).encode()).hexdigest()[:8], 16); ang = (h % 360) * math.pi / 180; rad = 0.003 + (h >> 9) % 30 / 10000.0
    lat, lon = ll[0] + rad * math.sin(ang), ll[1] + rad * math.cos(ang) / K
    k = county(lat, lon)
    if k is None: continue
    museum.append({"i": "nsm" + str(h), "a": round(lat, 5), "o": round(lon, 5), "c": CI["youth"], "s": SDOC,
                   "l": f"{kind} camp" + (" (active on the museum's list)" if active_ else " (closed per museum list)" if dated else " (historical list, status not verified)"),
                   "n": nm if nm.lower().startswith(("camp", "the")) or "reservation" in nm.lower() else nm, "k": k, "cd": 4 if active_ else (6 if not dated else 6), "lp": 1,
                   "x": {"Evidence": ev, "Location": f"Town only: {town if town != 'KANA' else 'Kanawauke Lakes, Harriman State Park, NY'}"},
                   "src": "https://njscoutmuseum.org/boy-scout-camps/" if kind == "Boy Scout" else "https://njscoutmuseum.org/girl-scout-camps/"})
print("Scout Museum camps: attached to existing", mattached, "| added town-level", len(museum))
former += museum

# ---------- pin town/ZIP-level camps to OSM features of the same name (any tags)
if os.path.exists("raw/osm_names.json"):
    ON = json.load(open("raw/osm_names.json"))
    otree = cKDTree([xy(r[0], r[1]) for r in ON]); otok = [toks(r[2]) | toks(r[3]) for r in ON]
    GENERIC = {"SCOUT", "SCOUTS", "BOY", "GIRL", "RESERVATION", "DAY", "COUNCIL", "LAKE", "LODGE", "HOTEL", "COUNTRY", "CLUB", "RETREAT", "CENTER", "HOUSE", "MOTEL", "INN", "COTTAGES", "COLONY", "BUNGALOWS", "YMCA", "YWCA"}
    from collections import Counter as _C
    TF = _C(t for ts in otok for t in ts)
    KINDW = [("HOTEL", r"HOTEL"), ("LODGE", r"LODGE"), ("COUNTRY CLUB", r"COUNTRY CLUB|GOLF"), ("BUNGALOW", r"BUNGALOW"), ("COLONY", r"COLONY"),
             ("RETREAT", r"RETREAT"), ("CAMP", r"CAMP|YMCA|SCOUT|RESERVATION"), ("YMCA", r"YMCA|CAMP"), ("SCOUT", r"SCOUT|CAMP|RESERVATION")]
    pinned = 0
    for f_ in former:
        if f_["lp"] == 0: continue
        tn = toks(f_["n"]); key = tn - GENERIC
        if not key: continue
        iscamp = f_["c"] in (CI["camp"], CI["youth"])
        def kind_ok(j):
            nm2 = ON[j][2] + " " + ON[j][3]; tg = ON[j][5]
            if iscamp: return bool(CAMPRE.search(nm2) or "summer_camp" in tg or "camp_site" in tg)
            return bool(RESORTRE.search(nm2) or re.search(r"hotel|resort|guest_house|motel", tg))
        NEARW = {"ROAD", "DRIVE", "LANE", "AVENUE", "STREET", "TRAIL", "LAKE", "POND", "BROOK", "CREEK", "PLACE", "COURT", "WAY", "RUN", "DAM"}
        def strict(j):
            ok2 = otok[j] - GENERIC - NEARW - {"CAMP", "CAMPGROUND", "CAMPS", "REGIONAL", "THE"}
            return key <= otok[j] and len(ok2 - key) == 0 and "parking" not in ON[j][5] and "casino" not in ON[j][5]
        if len(key) == 1 and (TF[next(iter(key))] > 4 or len(next(iter(key))) < 4): continue   # one common word is not enough
        if key <= {"AMERICA", "USA", "NEW", "JERSEY", "YORK", "PENNSYLVANIA", "NATIONAL"}: continue
        kinds = [rx for w, rx in KINDW if w in f_["n"].upper()]
        def kind_word(j):
            nm2 = (ON[j][2] + " " + ON[j][3]).upper()
            return all(re.search(rx, nm2) for rx in kinds) or bool(otok[j] & NEARW)
        cand = [j for j in otree.query_ball_point(xy(f_["a"], f_["o"]), 40) if strict(j) and kind_word(j) and (kind_ok(j) or (otok[j] & NEARW))]
        if not cand: continue
        pts = np.array([xy(ON[j][0], ON[j][1]) for j in cand])
        if len(cand) > 1 and np.ptp(pts, axis=0).max() > 1.5: continue   # several far-apart features share the name: leave it
        j = min(cand, key=lambda j: len(otok[j]))
        near_only = bool(otok[j] & NEARW)       # a road, lake or brook named after the camp: the camp is nearby, not exactly here
        f_["a"], f_["o"] = ON[j][0], ON[j][1]; f_["lp"] = 1 if near_only else 0; f_["zipapprox"] = 0
        tg_ = ON[j][5]
        if not near_only and tg_ and not re.search(r"abandoned|disused|ruins|demolished|razed", tg_):
            active_tag = re.search(r"leisure=|tourism=|camp_site|summer_camp|golf|club", tg_) or (not iscamp and "building=" in tg_)
            if active_tag:
                f_["cd"] = 4; f_["x"]["Status"] = f"OpenStreetMap maps a current feature here ({tg_}) with no abandoned tag, so the place is probably still in use"
        f_["x"]["Location"] = ("Near" if near_only else "Pinned to") + f" OSM feature '{ON[j][2] or ON[j][3]}' ({ON[j][5] or 'named feature'}), https://www.openstreetmap.org/{ {'n':'node','w':'way','r':'relation'}[ON[j][4][0]] }/{ON[j][4][1:]}"
        k2 = county(f_["a"], f_["o"]); f_["k"] = k2 if k2 is not None else f_["k"]
        pinned += 1
    print("pinned to OSM named features", pinned)
    # a pinned list entry that lands next to an existing site with its name is the same place: merge it
    from scipy.spatial import cKDTree as _T2
    base_ = S + camps; tb = _T2([xy(x["a"], x["o"]) for x in base_]); keep_ = []; merged_ = 0
    for f_ in former:
        key = toks(f_["n"]) - {"SCOUT", "SCOUTS", "BOY", "GIRL", "RESERVATION", "DAY", "COUNCIL", "CAMP"}
        hit = [base_[j] for j in tb.query_ball_point(xy(f_["a"], f_["o"]), 1.0) if key and key <= toks(base_[j].get("n", ""))] if f_["lp"] == 0 else []
        if hit:
            for h in hit:
                xx = h.setdefault("x", {})
                for kk, vv in f_["x"].items():
                    if kk != "Location": xx.setdefault(kk if kk not in xx else kk + " (2)", vv)
            merged_ += 1
        else: keep_.append(f_)
    former[:] = keep_; print("merged pinned entries into existing sites", merged_)

# ---------- FUDS (Army Corps formerly used defense sites)
fuds = []
for r in csv.DictReader(open("raw/haz/fuds_points.csv", encoding="utf-8-sig", errors="ignore")):
    try: lat, lon = float(r["Latitude (dd)"]), float(r["Longitude (dd)"])
    except: continue
    k = county(lat, lon)
    if k is None: continue
    desc = re.sub(r"\s+", " ", r.get("Feature Description") or "")[:600]
    fuds.append({"i": "fuds" + r["FUDS Unique Property Number"].strip(), "a": round(lat, 5), "o": round(lon, 5), "c": CI["military"],
                 "s": SDOC, "l": "Formerly used defense site (FUDS)", "n": (r.get("Feature Name") or "").title().strip(), "k": k, "cd": 6,
                 "x": {"History": desc, "Eligibility": r.get("Eligibility of FUDS Property", ""), "Property status": r.get("Property Status", ""),
                       "Current owner type": (r.get("Current Property Owner") or "").split(":")[0].title()},
                 "src": r.get("Link to Executive Management System Management Action Plan") or "https://www.usace.army.mil/Missions/Environmental/Formerly-Used-Defense-Sites/",
                 "fuds": 1})
print("FUDS in region", len(fuds))

for lst in (camps, former, fuds):
    for c in lst:
        c.pop("_t", None)
        if c.pop("_dw", False) or c.pop("_ws", False): c["water"] = 1
        S.append(c)

# ---------- Overture Maps: places marked permanently closed (Meta, Foursquare, Microsoft listings)
if os.path.exists("raw/overture/closed.parquet"):
    import duckdb
    DROP = {"atm", "shipping_or_delivery_service", "financial_service", "corporate_or_business_office", "real_estate_service",
            "professional_service", "b2b_service", "legal_service", "attorney_or_law_firm", "travel_service", "technical_service", "home_service", None}
    NIGHT = {"bar", "lounge", "nightlife_venue", "dance_club", "adult_entertainment_venue", "casino", "brewery", "music_venue", "pub", "karaoke", "hookah_lounge"}  # closed bars and clubs get their own category
    rows = duckdb.connect().execute("""SELECT id, name, cat, operating_status, confidence, lat, lon, addr, town, srcs, upd FROM read_parquet(""" + FSQ_SRC('raw/overture/closed.parquet') + """, union_by_name=true)
        WHERE NOT list_has_all(['BrightQuery','Overture'], list_distinct(srcs))""").fetchall()
    from scipy.spatial import cKDTree
    ex = [(x["a"], x["o"], set(toks(x.get("n", "")))) for x in S]
    tree = cKDTree([xy(a_, o_) for a_, o_, _ in ex])
    ob = 0; dup = 0
    for oid, nm, cat, stt, conf, lat, lon, addr, town, srcs, upd in rows:
        if cat in DROP or not nm or stt != "permanently_closed": continue   # temporarily closed is usually off-season
        k = county(lat, lon)
        if k is None: continue
        tn = toks(nm)
        if tn and any(tn <= ex[j][2] for j in tree.query_ball_point(xy(lat, lon), 0.08)): dup += 1; continue
        src_ = sorted(set(srcs) - {"Overture", "Overture-signals"})
        last = max([u for u in (upd or []) if u] or [""])[:10]
        S.append({"i": "ov" + oid[:16], "a": round(lat, 5), "o": round(lon, 5), "c": CI["closedbiz"], "s": meta["states"].index("disused"), **({"_sub": _sc} if (_sc := __import__("kinds").subcat(cat, nm)) else {}),
                  "l": "Closed " + (cat or "business").replace("_", " ") + ("" if stt == "permanently_closed" else " (temporarily)"),
                  "n": nm, "k": k, "cd": 6, "lp": 0,
                  "x": {"Listing": f"Marked {stt.replace('_', ' ')} in Overture Maps (from {', '.join(src_)})" + (f"; record updated {last}" if last else ""),
                        "Address": ", ".join(v for v in (addr, town) if v), "Note": "A closed listing means the business left. The space may already hold a new tenant, or the listing may be wrong."},
                  "src": "https://docs.overturemaps.org/guides/places/"})
        ob += 1
    print("Overture closed businesses added", ob, "| already mapped", dup)
# ---------- Wikidata: demolished / closed / ruined places
if os.path.exists("raw/wikidata/decay.json"):
    SKIP = re.compile(r"municipality|township|territorial|former entity|^business$|company|organization|county|borough|city|census|art gallery|record label|newspaper|band|team|club$|league|political", re.I)
    def wcat(t):
        t = (t or "").lower()
        if re.search(r"ghost town|destroyed|demolished", t): return "lost"
        if re.search(r"airport|aerodrome|airfield|bridge|station|railway|lighthouse|tunnel|canal|ferry", t): return "transport"
        if re.search(r"school|hospital|university|college|asylum|sanatorium|prison|jail|orphanage|library|courthouse|post office|museum", t): return "institution"
        if re.search(r"fort|battery|military|armory|missile|radar", t): return "military"
        if re.search(r"theat|cinema|movie|stadium|venue|arena|park|resort|hotel|casino|ballroom|nightclub|amusement|zoo|aquarium|pool|ski|golf|race", t): return "recreation"
        if re.search(r"mill|factory|plant|furnace|mine|quarry|dam|works|brewery|power", t): return "industry"
        if re.search(r"restaurant|store|shop|diner|bank|bar$", t): return "business"
        return "building"
    by = defaultdict(list)
    for r in json.load(open("raw/wikidata/decay.json")): by[r["i"]].append(r)
    wd = 0; wdup = 0
    from scipy.spatial import cKDTree as _T
    ex2 = [(x["a"], x["o"], toks(x.get("n", ""))) for x in S]; tr2 = _T([xy(a_, o_) for a_, o_, _ in ex2])
    for qid, rs in by.items():
        types = sorted({r.get("typeLabel", "") for r in rs} - {""})
        if types and all(SKIP.search(t) for t in types): continue
        m_ = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", rs[0]["c"])
        if not m_: continue
        lon, lat = float(m_.group(1)), float(m_.group(2))
        k = county(lat, lon)
        if k is None: continue
        nm = rs[0].get("iLabel", "")
        if re.fullmatch(r"Q\d+", nm): continue
        tn = toks(nm); near = tr2.query_ball_point(xy(lat, lon), 0.3)
        hit = [j for j in near if tn and (tn <= ex2[j][2] or ex2[j][2] and ex2[j][2] <= tn)]
        end = sorted({r["end"][:4] for r in rs if r.get("end")}); state = sorted({r["stateLabel"] for r in rs if r.get("stateLabel")})
        art = next((r["art"] for r in rs if r.get("art")), None)
        info = "Wikidata: " + ", ".join(types[:3]) + (f"; end date {', '.join(end)}" if end else "") + (f"; state of use {', '.join(state)}" if state else "")
        if hit:
            for j in hit:
                xx = S[j].setdefault("x", {}); xx.setdefault("Wikidata", info)
                S[j].setdefault("q", qid.rsplit("/", 1)[-1])
                if art and not S[j].get("w") and not str(S[j].get("src", "")).startswith("http"): S[j]["src"] = art
            wdup += 1; continue
        c_ = wcat(" ".join(types))
        demol = any(re.search(r"destroyed|demolished", t, re.I) for t in types + state)
        S.append({"i": "wd" + qid.rsplit("/", 1)[-1], "a": round(lat, 5), "o": round(lon, 5), "c": CI[c_], "s": SDOC,
                  "l": (types[0][:1].upper() + types[0][1:]) if types else "Former place", "n": nm, "k": k, "cd": 5 if demol else 6, "lp": 0,
                  "x": {"Record": info + ". An end date can mean closed, dissolved or demolished; check the article."},
                  "src": art or qid, "q": qid.rsplit("/", 1)[-1]})
        wd += 1
    print("Wikidata places added", wd, "| merged into existing", wdup)
# ---------- finer categories, decided by what each place was
SPLIT = [("brownfield", "Brownfields and contaminated land", r"brownfield|landfill|superfund"),
         ("mine", "Mines, quarries and pits", r"quarr|\bmine\b|mines|adit|shaft|\bpit\b|charcoal|kiln|furnace"),
         ("power", "Power, utilities and towers", r"power|generator|substation|storage tank|\btank\b|monitoring|tower|\bdam\b|reservoir|pumping|water works|telecom|antenna|mast"),
         ("hospital", "Hospitals, asylums and sanatoriums", r"hospital|clinic|asylum|sanatori|psychiatric|developmental|infirmary|nursing|almshouse|poor ?farm"),
         ("school", "Schools and colleges", r"school|college|universit|kindergarten|academy|seminary|dormitor|campus"),
         ("church", "Churches and religious buildings", r"church|chapel|temple|synagogue|mosque|convent|monastery|religious|place of worship|retreat house"),
         ("civic", "Prisons and civic buildings", r"prison|jail|penitentiary|reformatory|police|fire station|post office|library|court|town hall|city hall|government|armory|toll"),
         ("amuse", "Amusement parks, zoos and venues", r"amusement|zoo|aquarium|water ?park|theat|cinema|movie|stadium|venue|arena|rink|racing|race ?track|drive-in|bowling|ballroom|casino|miniature golf|roller"),
         ("farm", "Farms and farmsteads", r"farm|barn|silo|greenhouse|orchard|dairy|stable|homestead"),
         ("mansion", "Mansions and estates", r"mansion|\bestate\b|manor|villa|castle|chateau|hall\b"),
         ("house", "Houses", r"\bhouse\b|detached|bungalow|apartment|cottage|cabin|residence|homestead|dwelling")]
RECAT = {CI[k] for k in ("industry", "institution", "building", "recreation", "ruins", "lost", "transport") if k in CI}
for k, l, _ in SPLIT:
    if k not in CI: meta["cats"].append([k, l]); CI[k] = len(meta["cats"]) - 1
cmp_ = [(CI[k], re.compile(rx, re.I)) for k, _, rx in SPLIT]
moved = defaultdict(int)
for x in S:
    if x["c"] not in RECAT: continue
    txt = x.get("l", "") + " " + (x.get("n", "") if x["c"] in (CI["building"], CI["ruins"], CI["lost"]) else "")
    for ci, rx in cmp_:
        if rx.search(txt):
            if ci == CI["power"] and x["c"] == CI["transport"]: break
            x["c"] = ci; moved[ci] += 1; break
print("recategorised", {meta["cats"][k][1]: v for k, v in moved.items()})
meta["cats"][CI["industry"]][1] = "Factories, mills and industrial sites"
meta["cats"][CI["campus"]][1] = "Corporate and college campuses, limbo buildings"
MRX = re.compile(r"mansion|\bestate\b|manor|castle|chateau", re.I)
for x in S:
    if x["c"] == CI["campus"] and MRX.search(x.get("n", "") + " " + x.get("l", "")): x["c"] = CI["mansion"]
meta["cats"][CI["institution"]][1] = "Other institutions"

# ---------- burial grounds (small, family, abandoned or historic)
if os.path.exists("raw/osm_graves.json"):
    if "cemetery" not in CI: meta["cats"].append(["cemetery", "Burial grounds"]); CI["cemetery"] = len(meta["cats"]) - 1
    g = 0
    for e in json.load(open("raw/osm_graves.json")):
        t = e["t"]; k = county(e["lat"], e["lon"])
        if k is None: continue
        ab = any(t.get(z) for z in ("abandoned", "abandoned:landuse", "disused:amenity", "disused")) or t.get("historic") == "cemetery"
        S.append({"i": e["id"], "a": round(e["lat"], 5), "o": round(e["lon"], 5), "c": CI["cemetery"],
                  "s": meta["states"].index("abandoned") if ab else SDOC,
                  "l": ("Abandoned " if ab else "") + ("family burial ground" if t.get("grave_yard") == "family" or "family" in t.get("name", "").lower() else "burial ground" if t.get("amenity") == "grave_yard" else "historic cemetery"),
                  "n": t.get("name") or "Unnamed burial ground", "k": k, "cd": 6 if not ab else 1, "lp": 0,
                  "x": {k2: v for k2, v in t.items() if k2 in ("religion", "denomination", "start_date", "historic", "abandoned", "description", "inscription", "operator")}})
        g += 1
    print("burial grounds", g)

# ---------- Nike batteries and other military features from OSM, Nike list from Wikipedia
if os.path.exists("raw/osm_military.json"):
    ex3 = {x["i"] for x in S}; m_ = 0
    NIKE = re.compile(r"nike|missile|NY-?\d|PH-?\d|launch|radar|battery|bunker|fort\b|coast artillery|ordnance|arsenal|proving", re.I)
    for e in json.load(open("raw/osm_military.json")):
        t = e["t"]; nm = t.get("name") or t.get("old_name") or ""
        if e["id"] in ex3: continue
        lifecyc = any(z.split(":")[0] in ("disused", "abandoned", "was", "historic", "ruins") for z in t if ":" in z) or t.get("historic") or t.get("ruins")
        if not (NIKE.search(nm) or lifecyc): continue   # active bases stay off unless named as a relic
        k = county(e["lat"], e["lon"])
        if k is None: continue
        typ = t.get("historic") or t.get("military") or t.get("disused:military") or t.get("abandoned:military") or t.get("landuse") or "site"
        S.append({"i": e["id"], "a": round(e["lat"], 5), "o": round(e["lon"], 5), "c": CI["military"],
                  "s": meta["states"].index("disused") if lifecyc else SDOC, "l": ("Nike missile site" if re.search(r"nike|NY-?\d|PH-?\d", nm, re.I) else "Military " + str(typ).replace("_", " ")),
                  "n": nm or "Unnamed military feature", "k": k, "cd": 6, "lp": 0, "x": {k2: v for k2, v in t.items() if k2 in ("description", "start_date", "end_date", "historic", "operator", "wikipedia")}})
        m_ += 1
    print("military features added", m_)
if os.path.exists("raw/nike/sites.json"):
    tg2 = json.load(open("raw/geocache_towns.json")) if os.path.exists("raw/geocache_towns.json") else {}
    have = " ".join(x.get("n", "") for x in S if x["c"] == CI["military"]).upper().replace("-", "")
    nk = 0
    for r in json.load(open("raw/nike/sites.json")):
        code = r["code"].replace("-", "")
        if code.split("/")[0] in have: continue
        town = r["town"].split("[[")[-1].split("|")[0] + ("" if "," in r["town"] else ", New Jersey")
        ll = tg2.get(town)
        if not ll:
            q = urllib.parse.urlencode({"q": town, "format": "json", "limit": 1, "countrycodes": "us"})
            rr = subprocess.run(["curl", "-s", "-m", "20", "-A", "DecayAtlas/0.1", "https://nominatim.openstreetmap.org/search?" + q], capture_output=True, text=True)
            try: j_ = json.loads(rr.stdout)[0]; ll = [float(j_["lat"]), float(j_["lon"])]; tg2[town] = ll
            except Exception: continue
            time.sleep(1.1)
        k = county(ll[0], ll[1])
        if k is None: continue
        S.append({"i": "nike" + code, "a": round(ll[0] + 0.004, 5), "o": round(ll[1] - 0.004, 5), "c": CI["military"], "s": SDOC, "l": "Nike missile site",
                  "n": f"Nike battery {r['code']} ({re.sub(r'\[\[|\]\]', '', r['label'])})", "k": k, "cd": 6, "lp": 1,
                  "x": {"Location": "Town only; the battery's launch and control areas are usually a few km apart"}, "src": "https://en.wikipedia.org/wiki/List_of_Nike_missile_sites"})
        nk += 1
    json.dump(tg2, open("raw/geocache_towns.json", "w"))
    print("Nike batteries from Wikipedia list", nk)

# ---------- cross-check unverified sites against Overture listings of the same name nearby
if os.path.exists("raw/overture/all.parquet"):
    import duckdb
    LO = 4   # listed open in Overture counts as active
    ov = duckdb.connect().execute("SELECT name, cat, status, confidence, lat, lon, srcs, addr FROM 'raw/overture/all.parquet'").fetchall()
    ovt = cKDTree(np.array([xy(r[4], r[5]) for r in ov]))
    GEN2 = {"CAMP", "CAMPS", "THE", "INC", "LLC", "PARK", "CLUB", "COUNTRY", "LODGE", "HOTEL", "RESORT", "SCHOOL", "CHURCH", "CENTER", "HOUSE", "FORMER", "OLD", "RUINS", "SITE", "BUILDING"}
    COMPAT = re.compile(r"camp|resort|hotel|lodg|golf|country_club|inn|motel|retreat|youth|scout|summer|recreation|swim|bed_and_breakfast|vacation|cabin", re.I)
    lo = cl = 0
    for x in S:
        if x.get("cd", 0) not in (0, 6) or x["c"] in (CI["closedbiz"], CI.get("preserve", -1)) or str(x["i"]).startswith("ov"): continue
        key = toks(x.get("n", "")) - GEN2
        if not key or x.get("n", "").lower().startswith("unnamed"): continue
        best = None
        zipclub = x.get("lp", 0) == 2 and str(x["i"]).startswith("pws") and not CAMPRE.search(x.get("n", ""))
        if x.get("lp", 0) == 2 and not zipclub: continue          # ZIP points for camps are usually the owner's office: no basis for a match
        GEN3 = GEN2 | {"YMCA", "YWCA", "LODGE", "GOLF", "INN", "MOTEL", "CORP", "CO", "BOYS", "GIRLS", "DAY", "MOTOR", "SCOUT", "RESERVATION", "CAMPGROUND", "GROUND"}
        key = {t for t in key if t not in GEN3 and not t.isdigit()}
        if not key: continue
        for j in ovt.query_ball_point(xy(x["a"], x["o"]), 8.0 if zipclub else 0.25 if x.get("lp", 0) == 0 else 1.5):
            r = ov[j]; ok_ = {t for t in toks(r[0]) - GEN2 if t not in GEN3 and not t.isdigit()}
            if ok_ != key: continue                 # same distinctive words, no more and no fewer
            if set(r[6]) <= {"BrightQuery", "Overture"}: continue      # company registrations, not a place
            if best is None or (r[2] == "open") > (best[2] == "open") or r[3] > best[3]: best = r
        if not best: continue
        line = f"{best[0]} ({(best[1] or 'place').replace('_', ' ')}), listed {best[2].replace('_', ' ')}; sources {', '.join(sorted(set(best[6]) - {'Overture', 'Overture-signals'}))}"
        x.setdefault("x", {})["Overture listing"] = line
        if zipclub:
            if best[2] == "open" and best[3] >= 0.7 and COMPAT.search(best[1] or ""):
                x["a"], x["o"], x["lp"], x["cd"] = round(best[4], 5), round(best[5], 5), 0, 4; x["zipapprox"] = 0
                x["x"]["Location"] = f"Moved to the open Overture listing '{best[0]}' with the same name, within 8 km of the ZIP code"
                lo += 1
            continue
        if best[2] == "open" and best[3] >= 0.7:
            camp_like = x["c"] in (CI["camp"], CI["youth"], CI["recreation"]) or RESORTRE.search(x.get("n", "") or "")
            if x.get("cd", 0) == 6 and camp_like and COMPAT.search(best[1] or ""): x["cd"] = LO; lo += 1
        elif best[2] == "permanently_closed": cl += 1
    print("Overture cross-check: marked listed-open", lo, "| matched a closed listing", cl)
    # closed businesses: if a different business is listed open at the same spot, the space has been re-let
    RELET = {CI["business"], CI["closedbiz"]}; rl = 0; nt = 0
    def full_addr(a_):
        a_ = (a_ or "").upper().replace(".", "").replace(",", " ")
        a_ = re.sub(r"\b(SUITE|UNIT|APT|#)\b", "STE", a_)
        return " ".join(a_.split()) if re.match(r"\s*\d", a_) else None
    GROUP = [("food", r"restaurant|eatery|food|cafe|coffee|bar$|bar_|pizza|bakery|deli|diner|juice|ice_cream|dessert|tea|grill|pub|brewery|lounge"),
             ("lodging", r"hotel|motel|inn|lodging|resort|bed_and_breakfast|hostel|senior|retirement|assisted"),
             ("retail", r"store|shop|retail|boutique|apparel|pharmacy|market|outlet|dealer|supplies"),
             ("service", r"service|salon|spa|beauty|clinic|dental|health|care|fitness|gym|bank|office|school")]
    def grp(c_):
        for g_, rx in GROUP:
            if re.search(rx, c_ or ""): return g_
        return None
    for x in S:
        if x["c"] not in RELET or x.get("cd", 0) not in (0, 6): continue
        mine = full_addr((x.get("x") or {}).get("Address", "").split(",")[0])
        if not mine: continue                                            # no address: cannot tell a new tenant from a neighbour
        key = toks(x.get("n", "")) - GEN2
        g0 = grp(x.get("l", "").lower().replace(" ", "_"))
        cands = []
        for j in ovt.query_ball_point(xy(x["a"], x["o"]), 0.08):
            r = ov[j]
            if r[2] != "open" or set(r[6]) <= {"BrightQuery", "Overture"}: continue
            if full_addr((r[7] or "").split(",")[0]) != mine: continue
            if key and key & (toks(r[0]) - GEN2): continue
            cands.append(r)
        if len(cands) == 1 and (cands[0][3] or 0) >= 0.7 and g0 and grp(cands[0][1]) == g0:
            r = cands[0]; x["cd"] = 4
            x.setdefault("x", {})["Space now listed as"] = f"{r[0]} ({(r[1] or 'business').replace('_', ' ')}), open at the same address; sources {', '.join(sorted(set(r[6]) - {'Overture', 'Overture-signals'}))}"
            rl += 1
        elif cands:
            x.setdefault("x", {})["Also listed at this address"] = "; ".join(f"{r[0]} ({(r[1] or '').replace('_', ' ')})" for r in cands[:3]); nt += 1
    print("closed businesses re-let (strict)", rl, "| note only", nt)

# ---------- abandoned and possibly abandoned orchards
if "orchard" not in CI: meta["cats"].append(["orchard", "Abandoned and possibly abandoned orchards"]); CI["orchard"] = len(meta["cats"]) - 1
oc = defaultdict(int)
if os.path.exists("raw/orchard/nj_change.json"):
    for i_, r in enumerate(json.load(open("raw/orchard/nj_change.json"))):
        k = county(r["lat"], r["lon"])
        if k is None or r["acres"] < 0.5: continue
        now = (r["now"] or "natural cover").lower()
        S.append({"i": f"njlu{r['from']}_{i_}", "a": r["lat"], "o": r["lon"], "c": CI["orchard"], "s": SDOC, "cd": 6, "lp": 0, "A": r["acres"],
                  "l": "Former orchard, vineyard or nursery, now " + now, "n": f"Former orchard land ({r['acres']:g} acres)", "k": k,
                  "x": {"Land use record": f"NJDEP land use: orchard, vineyard, nursery or horticultural area (code 2200) in {r['from']}; {now} (code {r['code']}) by {r['to']}",
                        "Note": "The state's code lumps orchards with vineyards and nurseries, and the land may have changed again since " + r["to"] + "."},
                  "src": "https://mapsdep.nj.gov/arcgis/rest/services/Features/Land_lu/MapServer"})
        oc["NJDEP land-use change"] += 1
if os.path.exists("raw/orchard/osm.json"):
    seen_o = set()
    for e in json.load(open("raw/orchard/osm.json")):
        t = e["t"]
        if e["id"] in seen_o: continue
        seen_o.add(e["id"])
        k = county(e["lat"], e["lon"])
        if k is None: continue
        ab = any(t.get(z) == "orchard" for z in ("abandoned:landuse", "disused:landuse", "was:landuse")) or (t.get("landuse") == "orchard" and (t.get("abandoned") or t.get("disused")))
        if not ab and t.get("landuse") != "orchard": continue          # orchard names on other features are skipped
        nm = t.get("name") or ("Abandoned orchard" if ab else "Orchard")
        S.append({"i": e["id"], "a": round(e["lat"], 5), "o": round(e["lon"], 5), "c": CI["orchard"], "s": meta["states"].index("abandoned") if ab else SDOC,
                  "cd": 1 if ab else 6, "lp": 0, "l": "Abandoned orchard" if ab else "Orchard on park or preserve land", "n": nm, "k": k,
                  "x": {k2: v for k2, v in t.items() if k2 in ("trees", "crop", "species", "operator", "description", "start_date", "access")}, **({} if ab else {"orc_cand": 1})})
        oc["OSM abandoned" if ab else "OSM orchard (kept only if on park land)"] += 1
FRUIT = re.compile(r"orchard|apple|peach|cherr|berr|fruit|pick your own|u-?pick|cider|pear|plum", re.I)
if os.path.exists("raw/overture/closed.parquet"):
    import duckdb
    for oid, nm, cat, conf, lat, lon, addr, town, srcs in duckdb.connect().execute("""SELECT id, name, cat, confidence, lat, lon, addr, town, srcs FROM read_parquet(""" + FSQ_SRC('raw/overture/closed.parquet') + """, union_by_name=true)
            WHERE operating_status='permanently_closed' AND NOT list_has_all(['BrightQuery','Overture'], list_distinct(srcs))""").fetchall():
        if not nm or not FRUIT.search(nm) or cat not in ("farm", "farmers_market", "food_and_beverage_store", "agricultural_service", "winery", None, "shopping", "specialty_store"): continue
        k = county(lat, lon)
        if k is None: continue
        S.append({"i": "ovo" + oid[:16], "a": round(lat, 5), "o": round(lon, 5), "c": CI["orchard"], "s": meta["states"].index("disused"), "cd": 6, "lp": 0,
                  "l": "Closed orchard or fruit farm (listing)", "n": nm, "k": k,
                  "x": {"Listing": f"Marked permanently closed in Overture Maps (from {', '.join(sorted(set(srcs) - {'Overture', 'Overture-signals'}))})", "Address": ", ".join(v for v in (addr, town) if v),
                        "Note": "The farm stand or business closed; the trees may still stand, be farmed by someone else, or be gone."}})
        oc["Overture closed fruit business"] += 1
print("orchards", dict(oc))

# ---------- more classes: contaminated sites, landfills, dams and mills, gardens, ski areas, demolished historic properties, lost developed land
def addcat(k, l):
    if k not in CI: meta["cats"].append([k, l]); CI[k] = len(meta["cats"]) - 1
addcat("contam", "Contaminated sites (NJDEP, EPA Superfund)"); addcat("landfill", "Landfills and dumps"); addcat("water", "Dams, mills and waterworks")
addcat("garden", "Gardens and arboretums"); addcat("ski", "Ski areas and winter sports"); addcat("oddity", "Wrecks, towers and oddities")
meta["cats"][CI["lost"]][1] = "Ghost towns, lost and demolished places"
meta["cats"][CI["brownfield"]][1] = "Brownfields"
nadd = defaultdict(int); have_ids = {x["i"] for x in S}
def add(rec, tag):
    S.append(rec); have_ids.add(rec["i"]); nadd[tag] += 1
# NJDEP Known Contaminated Sites
if os.path.exists("raw/haz/kcsl_pts.json"):
    for lat, lon, nm, st, lvl, pi in json.load(open("raw/haz/kcsl_pts.json")):
        k = county(lat, lon)
        if k is None: continue
        add({"i": f"kcs{pi}_{round(lat*1e4)}", "a": round(lat, 5), "o": round(lon, 5), "c": CI["contam"], "s": SDOC, "cd": 0, "lp": 0,
             "l": "Known contaminated site" + (f" ({ {'C1': 'limited groundwater', 'C2': 'moderate', 'C3': 'complex, large'}.get(lvl, lvl)} remediation)" if lvl else ""),
             "n": (nm or "Unnamed site").title(), "k": k, "x": {"NJDEP status": f"{st}; remedial level {lvl}" if lvl else st, "Program interest": pi},
             "src": "https://www.nj.gov/dep/srp/kcsnj/"}, "NJDEP contaminated")
# EPA Superfund NPL
if os.path.exists("raw/epa/npl.json"):
    acres = {f["attributes"]["EPA_ID"]: f["attributes"].get("GIS_AREA") for f in json.load(open("raw/epa/bounds.json")).get("features", [])}
    for f in json.load(open("raw/epa/npl.json")).get("features", []):
        a_ = f["attributes"]; g = f.get("geometry") or {}
        lat, lon = g.get("y") or a_.get("Latitude"), g.get("x") or a_.get("Longitude")
        if lat is None: continue
        k = county(lat, lon)
        if k is None: continue
        ac = acres.get(a_["Site_EPA_ID"])
        add({"i": "npl" + a_["Site_EPA_ID"], "a": round(lat, 5), "o": round(lon, 5), "c": CI["contam"], "s": SDOC, "cd": 0, "lp": 0,
             "l": f"Superfund (NPL) site, {a_.get('Status') or 'status not given'}", "n": (a_["Site_Name"] or "").title(), "k": k, **({"A": round(ac, 1)} if ac else {}),
             "x": {"EPA status": a_.get("Status"), "Hazard ranking score": a_.get("Site_Score"), "Site acres": round(ac, 1) if ac else None},
             "src": a_.get("Site_Progress_Profile") or "https://www.epa.gov/superfund"}, "EPA Superfund")
# EPA ACRES brownfields and NJDEP Brownfield Development Areas
if os.path.exists("raw/epa/acres.json"):
    for r in json.load(open("raw/epa/acres.json")):
        k = county(r["lat"], r["lon"])
        if k is None: continue
        add({"i": f"acr{r['PROPERTY_ID']}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["brownfield"], "s": SDOC, "cd": 0, "lp": 0,
             "l": "EPA-funded brownfield property", "n": (r.get("PROPERTY_NAME") or "Brownfield property").title(), "k": k,
             "x": {"Address": ", ".join(v for v in (r.get("ADDRESS1"), r.get("CITY")) if v)}, "src": "https://www.epa.gov/brownfields"}, "EPA brownfields")
if os.path.exists("raw/njdep/bda.json"):
    for i_, r in enumerate(json.load(open("raw/njdep/bda.json"))):
        k = county(r["lat"], r["lon"])
        if k is None: continue
        add({"i": f"bda{i_}", "a": r["lat"], "o": r["lon"], "c": CI["brownfield"], "s": SDOC, "cd": 0, "lp": 0, "A": r.get("ACRES"),
             "l": "Brownfield Development Area parcel", "n": (r.get("BROWNFIELD_NAME") or r.get("PROP_LOC") or "Brownfield parcel").title(), "k": k,
             "x": {"Area": r.get("BDA_NAME"), "Status": r.get("OVERALL_SITE_STATUS"), "Contamination confirmed": r.get("CONFIRM_CONTAM"), "Acres": r.get("ACRES")}}, "NJDEP brownfield areas")
if os.path.exists("raw/njdep/landfills.json"):
    for i_, r in enumerate(json.load(open("raw/njdep/landfills.json"))):
        k = county(r["lat"], r["lon"])
        if k is None: continue
        add({"i": f"lf{i_}", "a": r["lat"], "o": r["lon"], "c": CI["landfill"], "s": SDOC, "cd": 0, "lp": 0, "A": round(r["m2"] / 4046.86, 1),
             "l": "Solid waste landfill", "n": (r.get("FACILITY_NAME") or "Landfill").title(), "k": k,
             "x": {"Address": ", ".join(v for v in (r.get("ADDRESS"), r.get("MUNICIPALITY")) if v), "Acres": round(r["m2"] / 4046.86, 1)}}, "NJDEP landfills")
# dams from the National Inventory of Dams: poor or unsatisfactory, not operating normally, or built before 1900
if os.path.exists("raw/nid/region.json"):
    for r in json.load(open("raw/nid/region.json")):
        cond_ = r.get("Condition Assessment"); op = r.get("Operational Status") or ""; yr = r.get("Year Completed") or ""
        old = yr.isdigit() and int(yr) < 1900
        if not (cond_ in ("Poor", "Unsatisfactory") or (op and op not in ("Normal Operations", "Not Applicable")) or old): continue
        lat, lon = float(r["Latitude"]), float(r["Longitude"]); k = county(lat, lon)
        if k is None: continue
        add({"i": "nid" + r["NID ID"], "a": round(lat, 5), "o": round(lon, 5), "c": CI["water"], "s": SDOC, "cd": 0, "lp": 0,
             "l": ("Dam in " + cond_.lower() + " condition") if cond_ in ("Poor", "Unsatisfactory") else ("Dam built " + yr if old else "Dam"),
             "n": (r.get("Dam Name") or "Dam").title(), "k": k,
             "x": {"Built": yr, "Purpose": r.get("Primary Purpose"), "Condition": cond_, "Status": op, "Hazard potential": r.get("Hazard Potential Classification"),
                   "Height (ft)": r.get("NID Height (Ft)"), "Stream": r.get("River or Stream Name"), "Owner type": r.get("Primary Owner Type")},
             "src": "https://nid.sec.usace.army.mil/"}, "NID dams")
# NJ historic properties recorded as demolished
for fn, kind in (("raw/njdep/hist_props.json", "property"), ("raw/njdep/hist_feats.json", "feature")):
    if not os.path.exists(fn): continue
    for i_, r in enumerate(json.load(open(fn))):
        k = county(r["lat"], r["lon"])
        if k is None: continue
        nm = r.get("NAME") or r.get("FEATNAME") or "Historic " + kind
        add({"i": f"hp{kind[0]}{i_}", "a": r["lat"], "o": r["lon"], "c": CI["lost"], "s": SDOC, "cd": 5, "lp": 0,
             "l": "Demolished historic " + kind, "n": nm.title() if nm.isupper() else nm, "k": k,
             "x": {"Address": r.get("ADDRESS"), "Register status": r.get("STATUS"), "Period": "–".join(str(v) for v in (r.get("POS_BEG"), r.get("POS_END")) if v),
                   "Notes": (r.get("NOTES") or "")[:300]}, "src": "https://www.nj.gov/dep/hpo/"}, "NJ demolished historic")
# NJDEP land use change: developed land that went back to field, brush or forest
if os.path.exists("raw/orchard/nj_devchange.json"):
    def devcat(was):
        w = (was or "").upper()
        if "RESIDENTIAL" in w: return "house", "Former house site"
        if "INDUSTRIAL" in w: return "industry", "Former industrial land"
        if "COMMERCIAL" in w: return "business", "Former commercial land"
        if "RECREATION" in w or "ATHLETIC" in w: return "recreation", "Former recreation grounds"
        if "MILITARY" in w: return "military", "Former military land"
        if "TRANSPORTATION" in w or "UTILIT" in w: return "transport", "Former transport or utility land"
        return "lost", "Former built-up land"
    for i_, r in enumerate(json.load(open("raw/orchard/nj_devchange.json"))):
        w = (r.get("was") or "").upper()
        if "STORMWATER" in w or "MANAGED WETLAND" in w or "CEMETER" in w: continue
        # Parks, camps and ball fields going back to woods are not decay; they cluttered
        # camps and parks with "Former recreation grounds" (Guy, 4 Dec 2026).
        if "RECREATION" in w or "ATHLETIC" in w: continue
        if r["acres"] < (2 if "OTHER URBAN" in w else 0.5): continue
        k = county(r["lat"], r["lon"])
        if k is None: continue
        ck, lab = devcat(w)
        add({"i": f"njdev{r['from']}_{i_}", "a": r["lat"], "o": r["lon"], "c": CI[ck], "s": SDOC, "cd": 6, "lp": 0, "A": r["acres"],
             "l": f"{lab}, now {(r.get('now') or 'natural cover').lower()}", "n": f"{lab} ({r['acres']:g} acres)", "k": k,
             "x": {"Land use record": f"NJDEP land use: {(r.get('was') or '').lower()} in {r['from']}; {(r.get('now') or '').lower()} by {r['to']}",
                   "Note": "Usually a demolished or abandoned homestead, works or grounds. Check imagery: some sites were rebuilt after " + r["to"] + "."},
             "src": "https://mapsdep.nj.gov/arcgis/rest/services/Features/Land_lu/MapServer"}, "NJDEP developed-to-natural")
# OSM extra classes
if os.path.exists("raw/osm_classes.json"):
    HC = {"mill": "water", "watermill": "water", "windmill": "industry", "dam": "water", "aqueduct": "water", "canal": "water", "lock": "water",
          "kiln": "industry", "lime_kiln": "industry", "furnace": "industry", "forge": "industry", "charcoal_pile": "industry", "factory": "industry", "industrial": "industry",
          "mine": "mine", "mine_shaft": "mine", "adit": "mine", "quarry": "mine", "manor": "mansion", "mansion": "mansion", "castle": "mansion",
          "house": "house", "building": "building", "farm": "farm", "school": "school", "church": "church", "chapel": "church", "monastery": "church",
          "railway_station": "transport", "train_station": "transport", "station": "transport", "tunnel": "transport", "bridge": "transport", "tollhouse": "transport",
          "lighthouse": "transport", "wreck": "oddity", "ship": "oddity", "aircraft": "oddity", "vehicle": "oddity", "tank": "oddity", "tower": "oddity",
          "fort": "military", "bunker": "military", "archaeological_site": "lost", "camp": "recreation", "hospital": "hospital", "prison": "civic", "ice_house": "farm"}
    LIFE = re.compile(r"^(abandoned|disused|ruins|was|demolished|razed|removed):")
    for oid, e in json.load(open("raw/osm_classes.json")).items():
        if oid in have_ids: continue
        t = e["t"]; nm = t.get("name") or t.get("old_name") or ""
        life = any(LIFE.match(z) for z in t) or t.get("ruins") == "yes" or t.get("abandoned") == "yes" or t.get("disused") == "yes"
        h = t.get("historic"); ck = None; lab = None; active = False
        if h in HC: ck = HC[h]; lab = "Historic " + h.replace("_", " ")
        elif t.get("waterway") in ("dam", "weir"): ck = "water"; lab = ("Breached dam" if "breach" in json.dumps(t).lower() else t["waterway"].title()); active = not life
        elif t.get("leisure") == "garden" or "arboretum" in nm.lower(): ck = "garden"; lab = ("Arboretum" if "arboretum" in (nm + t.get("garden:type", "")).lower() else (t.get("garden:type", "estate") + " garden").capitalize()); active = not life
        elif t.get("landuse") == "landfill": ck = "landfill"; lab = "Landfill"
        elif t.get("landuse") == "winter_sports": ck = "ski"; lab = "Ski area"; active = not life
        elif t.get("landuse") == "quarry":
            if not (life or re.search(r"old|former|abandoned|historic", nm, re.I)): continue
            ck = "mine"; lab = "Former quarry"
        elif t.get("man_made") == "tower" and re.search(r"observation|lookout|fire", t.get("tower:type", "")): ck = "oddity"; lab = "Fire lookout or observation tower"; active = not life
        elif t.get("man_made") in ("adit", "mineshaft"): ck = "mine"; lab = t["man_made"].capitalize()
        elif t.get("man_made") in ("water_tower", "chimney", "gasometer", "silo", "kiln", "works", "wastewater_plant", "storage_tank", "lighthouse", "bunker_silo", "reservoir_covered"):
            ck = {"water_tower": "power", "lighthouse": "transport", "silo": "farm", "bunker_silo": "farm"}.get(t["man_made"], "industry"); lab = t["man_made"].replace("_", " ").capitalize(); active = not life
        elif t.get("amenity") == "cinema": ck = "amuse"; lab = "Drive-in theater"; active = not life
        elif t.get("amenity") == "library": ck = "civic"; lab = "Carnegie library"; active = not life
        elif t.get("aeroway") in ("aerodrome", "airstrip"):
            if not life: continue
            ck = "transport"; lab = "Former airfield"
        elif t.get("building") in ("greenhouse", "barn", "silo", "farm_auxiliary", "stable", "cowshed"): ck = "farm"; lab = t["building"].replace("_", " ").capitalize(); active = not life
        elif t.get("building") in ("hangar",): ck = "transport"; lab = "Hangar"; active = not life
        elif t.get("building") in ("grandstand",): ck = "amuse"; lab = "Grandstand"; active = not life
        elif t.get("building") in ("bunker",): ck = "military"; lab = "Bunker"
        elif t.get("building") == "ruins": ck = "ruins"; lab = "Ruined building"
        if not ck or ck not in CI: continue
        if life: lab = "Former " + lab[0].lower() + lab[1:] if not lab.startswith(("Former", "Historic", "Breached")) else lab
        k = county(e["lat"], e["lon"])
        if k is None: continue
        rec = {"i": oid, "a": round(e["lat"], 5), "o": round(e["lon"], 5), "c": CI[ck], "s": meta["states"].index("abandoned") if life else SDOC,
               "cd": 4 if active else (1 if life else 0), "lp": 0, "l": lab, "n": nm or lab, "k": k,
               "x": {k2: v for k2, v in t.items() if k2 in ("description", "start_date", "end_date", "historic:civilization", "heritage", "operator", "inscription", "material", "wikipedia")}}
        if e.get("bb"):
            y_0, x_0, y_1, x_1 = e["bb"]; rec["A"] = round((y_1 - y_0) * 110570 * (x_1 - x_0) * 111320 * math.cos(math.radians(e["lat"])) / 4046.86 * 0.6, 2)
        add(rec, "OSM " + ck)
# lists found by searching: former Carnegie libraries, lost ski areas (NELSAP), former NJ malls, fully retired power plants (EIA via PUDL)
if os.path.exists("raw/more/lists.json"):
    for i_, r in enumerate(json.load(open("raw/more/lists.json"))):
        if "lat" not in r: continue
        k = county(r["lat"], r["lon"])
        if k is None: continue
        if r["kind"] == "carnegie":
            add({"i": f"cgl{i_}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["civic"], "s": SDOC, "cd": 5 if r["demolished"] else 4, "lp": r.get("lp", 1),
                 "l": "Demolished Carnegie library" if r["demolished"] else "Former Carnegie library, building in other use", "n": r["name"], "k": k,
                 "x": {"Address": r.get("addr"), "Status": r.get("note")}, "src": f"https://en.wikipedia.org/wiki/List_of_Carnegie_libraries_in_{ {'NJ': 'New_Jersey', 'PA': 'Pennsylvania', 'NY': 'New_York'}[r['state']]}"}, "Carnegie libraries")
        elif r["kind"] == "ski":
            add({"i": f"nelsap{i_}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["ski"], "s": meta["states"].index("abandoned"), "cd": 6, "lp": r.get("lp", 1),
                 "l": "Lost ski area", "n": r["name"], "k": k, "x": {"Town": r["town"], "Location": "Town-level point; the slope is usually on a nearby hillside" if r.get("lp", 1) else ""},
                 "src": r["url"]}, "NELSAP lost ski areas")
        elif r["kind"] == "mall":
            add({"i": f"mall{i_}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["business"], "s": meta["states"].index("disused"), "cd": 6, "lp": r.get("lp", 1),
                 "l": "Former shopping mall", "n": r["name"], "k": k, "x": {"Town": r["town"], "Retail space (sq ft)": r.get("sqft"), "Opened": r.get("opened"), "Closed": r.get("closed"), "Notes": r.get("note")},
                 "src": "https://en.wikipedia.org/wiki/List_of_shopping_malls_in_New_Jersey#Former_shopping_malls"}, "former malls")
if os.path.exists("raw/more/retired_plants.json"):
    for r in json.load(open("raw/more/retired_plants.json")):
        if (r.get("mw") or 0) < 5 or re.search(r"solar|storage", r.get("fuels") or "", re.I): continue
        k = county(r["lat"], r["lon"])
        if k is None: continue
        part = r.get("retired", 0) < r.get("gens", 0)
        if part and re.search(r"solar|storage|wind", r.get("fuels_retired") or "", re.I): continue
        add({"i": f"eia{r['id']}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["power"], "s": meta["states"].index("disused"), "cd": 6, "lp": 0,
             "l": (f"Power plant with retired units ({r.get('fuels_retired') or 'fuel unknown'}); newer units still run" if part else f"Retired power plant ({r.get('fuels') or 'fuel unknown'})"), "n": r["name"], "k": k,
             "x": {"Capacity (MW)": round(r["mw"], 1), "Generators": r["gens"], **({"Retired": f"{r['retired']} of {r['gens']} generators, {round(r.get('mw_retired') or 0)} MW"} if part else {}),
                   "Last unit retired": (r.get("last_retired") or "")[:7], "Town": r.get("city"),
                   **({"Note": "Part of the site is an operating power plant. Retired buildings may stand next to live equipment."} if part else {})},
             "src": "https://www.eia.gov/electricity/data/eia860/"}, "EIA retired plants")
print("new classes", dict(nadd))

# ---------- size: largest building near the point (Overture footprints), and site acreage where known
if os.path.exists("raw/overture/bigbuildings.parquet"):
    import duckdb
    bb_ = duckdb.connect().execute("SELECT lat, lon, m2, name FROM 'raw/overture/bigbuildings.parquet'").fetchall()
    btree = cKDTree(np.array([xy(r[0], r[1]) for r in bb_]))
    meta["size"] = ["Small", "Medium", "Large", "Huge", "Size unknown"]
    for x in S:
        bm = 0
        if x.get("lp", 0) == 0:
            for j in btree.query_ball_point(xy(x["a"], x["o"]), 0.06):
                bm = max(bm, bb_[j][2])
        ac = x.get("A") or 0
        try: ac = float(ac)
        except Exception: ac = 0
        if bm: x["bm"] = round(bm)
        if x.get("lp", 0) != 0 and not ac: x["sz"] = 4; continue
        x["sz"] = 3 if bm >= 20000 or ac >= 100 else 2 if bm >= 5000 or ac >= 10 else 1 if bm >= 1000 or ac >= 2 else 0
    print("size classes", dict(collections.Counter(x.get("sz", 4) for x in S)))

# ---------- status reports from the user (dated), applied last
OPEN_CD = 4
meta["cond"][4] = "Active: operating, reopened or reused"
USER = {"w1546603174": (OPEN_CD, "Reported still open (Girl Scouts) by the map owner, 26 Nov 2026"),
        "w265349067": (OPEN_CD, "Reported still open (JCC MetroWest) by the map owner, 26 Nov 2026"),
        "pwsNJ1432302": (OPEN_CD, "Reported still open by the map owner, 26 Nov 2026"),
        "pwsNJ0114300": (OPEN_CD, "Reported open by the map owner, 26 Nov 2026"),
        "pwsNJ0336226": (OPEN_CD, "Reported open by the map owner, 26 Nov 2026"),
        "wp7432517": (OPEN_CD, "Restored historic village, open to visitors; counted as reopened (map owner, 26 Nov 2026)"),
        "wdQ5337924": (OPEN_CD, "Building now Winslow Township High School (map owner, 26 Nov 2026)"),
        "ov568fbcb4-0b70-4f": (OPEN_CD, "Now New Standard senior living (map owner, 26 Nov 2026)"),
        "nsm3783655814": (6, "Some abandoned structures remain, far fewer than at Batsto (map owner, 26 Nov 2026)")}
# records the map owner says are the same place: fold the first into the second
MERGE = {"pwsNJ0711202": "pwsNJ1432302",                        # Harbor Hills Camp and Grove -> Harbor Hills Day Camp
         "pwsNJ1006303": "nsm128788479", "pwsNJ1009200": "nsm128788479"}   # YMCA Camp Carr -> Camp Buck site
NOTE = {"nsm128788479": ("Camp Buck / YMCA Camp Carr", "Map owner reports YMCA Camp Carr is at the current Camp Buck site (26 Nov 2026).")}
byid = {x["i"]: x for x in S}
for a_, b_ in MERGE.items():
    if a_ in byid and b_ in byid:
        xa, xb = byid[a_], byid[b_]; xx = xb.setdefault("x", {})
        for kk, vv in (xa.get("x") or {}).items():
            if kk in ("Location", "Meaning"): continue
            k2 = kk
            while k2 in xx and xx[k2] != vv: k2 += " (more)"
            xx[k2] = vv
        xx.setdefault("Also recorded as", ""); xx["Also recorded as"] = "; ".join(v for v in (xx["Also recorded as"], xa.get("n", "")) if v)
S[:] = [x for x in S if x["i"] not in MERGE]
FIXES = {"n5435895272": {"n": "BOMARC missile accident site (Plumsted, near New Egypt)", "l": "Cold War nuclear missile site, 1960 plutonium accident", "cd": 6,
            "x": {"History": "Boeing-Michigan Aeronautical Research Center (BOMARC) air defense missile base. On 7 June 1960 a fire destroyed a nuclear-armed missile in shelter 204 and released weapons-grade plutonium; highly enriched and depleted uranium were also found.",
                  "Cleanup": "Most contamination was capped in concrete and asphalt; about 22,000 cubic yards of soil and debris were removed by 2004 and shipped to a licensed disposal site. Later surveys judged the site acceptable for unrestricted use.",
                  "Access": "NO ENTRY: inside the Range and Impact Area of Joint Base McGuire-Dix-Lakehurst (live-fire ranges)."},
            "src": "https://en.wikipedia.org/wiki/BOMARC_missile_accident_site"},
         "fuds" : None}
for x in S:
    f_ = FIXES.get(x["i"])
    if f_:
        for kk, vv in f_.items():
            if kk == "x": x.setdefault("x", {}).update(vv)
            else: x[kk] = vv
    elif x.get("n") == "Iona Island Naval Ammunition Depot":
        x["l"] = "Former naval ammunition depot (1899–1947), now a bird sanctuary"
        x.setdefault("x", {}).update({"Now": "Part of Bear Mountain State Park; a National Natural Landmark and bald eagle wintering area. The causeway is open; most of the island east of the railroad is closed to protect habitat.",
                                       "Army Corps cleanup": "Formerly Used Defense Site with two projects: munitions (decision document February 2023) and hazardous waste (proposed plan June 2026). Records are kept at the Bear Mountain State Park administration building."})
for i_, (nm_, note_) in NOTE.items():
    for x in S:
        if x["i"] == i_: x["n"] = nm_; x.setdefault("x", {})["Status report"] = note_
# active campgrounds from OSM are operating places kept for water access, not reuse of a ruin
for x in S:
    if x["c"] == CI["camp"] and x.get("cd") == 4 and x["s"] == SDOC: x["cd"] = OPEN_CD
for x in S:
    if x["i"] in USER:
        x["cd"], note = USER[x["i"]]; x.setdefault("x", {})["Status report"] = note

meta["lp"] = ["Exact", "Approximate (town or area)", "ZIP code only"]
for x in S:
    if "lp" not in x:
        note = (x.get("x") or {}).get("Notes", "")
        x["lp"] = 1 if "Approximate location" in note else 0
# ---------- KCSL for the rater
kc = []
for f in json.load(open("raw/haz/nj_kcsl.json")):
    g = f.get("geometry"); a = f["attributes"]
    if not g: continue
    kc.append([round(g["y"], 5), round(g["x"], 5), a.get("PI_NAME") or "", a.get("STATUS") or "", a.get("REM_LEVEL") or "", a.get("PI_NUMBER") or ""])
json.dump(kc, open("raw/haz/kcsl_pts.json", "w"))
print("KCSL points", len(kc), "total sites", len(S))
json.dump(d, open("site/data/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
