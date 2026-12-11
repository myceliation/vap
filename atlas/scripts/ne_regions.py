"""Build the Northeast regions of the Decay Atlas, outside the core region (NJ plus two rings of counties).

Regions (each becomes its own data site, myceliation.github.io/atlas-data-<id>/):
  ny  rest of New York            pa  rest of Pennsylvania          md  rest of Maryland, Delaware, DC
  ne  Connecticut, Rhode Island, Massachusetts, Vermont, New Hampshire, Maine
  ca  Quebec (south of 52 N), New Brunswick, Nova Scotia, Prince Edward Island

Places: the Northeast OpenStreetMap / Wikidata / USGS MRDS / MSHA / FCC / provincial mine layer (data/ne/places.json,
with refuge ratings in data/ne/refuge.json), Overture Maps permanently closed places, EPA Superfund (NPL) sites and
EPA-funded brownfields (ACRES), formerly used defense sites (FUDS), dams from the National Inventory of Dams, fully
retired power plants (EIA-860 via PUDL), and pins from the shared explorer lists.
Basemap: Census cartographic county boundaries; Natural Earth (public domain) lakes, rivers, major roads, parks and
provinces; abandoned rail from OpenStreetMap.
Writes ne/<id>/site/data/sites.json, base.json, lines.json; then run make_lod.py, tile_base.py and split_data.py in ne/<id>/.

Inputs: ne/raw/ (county500k.zip, ne_10m_*.geojson, closed.parquet, npl.json, acres.json, retired_plants.json),
raw/haz/fuds_points.csv, raw/nid/nation.csv, raw/gmaps/gmaps_lists.csv, raw/union.pkl, VAPDIR/data/ne/*.json."""
import csv, io, json, math, os, pickle, re, sys, zipfile
def FSQ_SRC(base):  # Overture closed places, plus Foursquare's (fetch_fsq_closed.py) when present
    import os
    fs = [base] + (["raw/fsq/closed.parquet"] if os.path.exists("raw/fsq/closed.parquet") else [])
    return "[" + ",".join("'" + f + "'" for f in fs) + "]"

from collections import Counter, defaultdict
import duckdb, shapefile
from shapely.geometry import shape, Point, Polygon, MultiPolygon, LineString, box, mapping
from shapely.ops import unary_union
from shapely.strtree import STRtree
from scipy.spatial import cKDTree

VAP = os.environ.get("VAPDIR", "/home/claude/myceliation/vap")
csv.field_size_limit(10 ** 8)
REG = {"ny": ["NY"], "pa": ["PA"], "md": ["MD", "DE", "DC"], "ne": ["CT", "RI", "MA", "VT", "NH", "ME"], "ca": ["QC", "NB", "NS", "PE"]}
ST_OF = {s: r for r, ss in REG.items() for s in ss}
NAMES = {"QC": "Quebec", "NB": "New Brunswick", "NS": "Nova Scotia", "PE": "Prince Edward Island"}
CORE = pickle.load(open("raw/union.pkl", "rb")).buffer(0)
core_meta = json.load(open("site/data/sites.json"))["meta"]
CATS = [c[0] for c in core_meta["cats"]]; CI = {k: i for i, k in enumerate(CATS)}
STATES = core_meta["states"]; SI = {k: i for i, k in enumerate(STATES)}

# ---------------- counties ----------------
z = zipfile.ZipFile("ne/raw/county500k.zip"); base = "cb_2023_us_county_500k"
rd = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), shx=io.BytesIO(z.read(base + ".shx")), dbf=io.BytesIO(z.read(base + ".dbf")))
F = [f[0] for f in rd.fields[1:]]
counties = []  # dict(n, st, reg, poly)
for sr in rd.iterShapeRecords():
    a = dict(zip(F, sr.record)); st = a["STUSPS"]
    if st not in ST_OF: continue
    g = shape(sr.shape.__geo_interface__).buffer(0)
    if CORE.contains(g.representative_point()): continue
    nm = a["NAMELSAD"] if st != "DC" else "District of Columbia"
    counties.append({"n": nm, "st": st, "reg": ST_OF[st], "poly": g})
for f in json.load(open("ne/raw/ne_10m_admin_1_states_provinces.geojson"))["features"]:
    p = f["properties"]; code = (p.get("postal") or "")
    if p.get("adm0_a3") != "CAN" or code not in NAMES: continue
    g = shape(f["geometry"]).buffer(0)
    if code == "QC": g = g.intersection(box(-80, 44, -57, 52))
    counties.append({"n": NAMES[code], "st": code, "reg": "ca", "poly": g})
CT_ = STRtree([c["poly"] for c in counties])
def county_of(lat, lon):
    p = Point(lon, lat)
    for i in CT_.query(p):
        if counties[i]["poly"].contains(p): return int(i)
    return None
print("counties", Counter(c["reg"] for c in counties))

sites = defaultdict(list)  # reg -> list of site dicts (k = global county index; remapped per region at the end)
def add(s):
    k = county_of(s["a"], s["o"])
    if k is None: return False
    s["k"] = k; sites[counties[k]["reg"]].append(s); return True

# ---------------- Northeast OSM / Wikidata / mines / FCC layer ----------------
P = json.load(open(f"{VAP}/data/ne/places.json")); RF = json.load(open(f"{VAP}/data/ne/refuge.json"))
fi = {f: i for i, f in enumerate(P["fields"])}
SRCN = P["srcs"]; KINDS = P["kinds"]; STATS = P["statuses"]; PC = P["cats"]
def ne_cat(cat, kind):
    k = kind.lower()
    if cat == "Mines & quarries": return "mine"
    if cat == "Ruins": return "ruins"
    if cat == "Brownfields": return "brownfield"
    if cat == "Ghost towns": return "lost"
    if cat == "Wrecks": return "oddity"
    if cat == "Military & Cold War": return "military"
    if cat == "Towers & masts": return "power"
    if cat == "Closed businesses": return "business"
    if cat == "Rail & transport": return "transport"
    if cat == "Industrial & power":
        if re.search(r"dam|weir|water|reservoir|mill pond", k): return "water"
        if re.search(r"power|plant|station|substation|generator|nuclear|turbine", k): return "power"
        return "industry"
    if cat == "Institutions":
        if re.search(r"school|college|university|academy", k): return "school"
        if re.search(r"worship|church|chapel|synagogue|temple|mosque|monastery|convent", k): return "church"
        if re.search(r"hospital|sanatorium|asylum|clinic", k): return "hospital"
        if re.search(r"prison|jail|court|police|fire|post office|town hall|library", k): return "civic"
        return "institution"
    if cat == "Leisure & lodging":
        if re.search(r"camp", k): return "camp"
        if re.search(r"ski", k): return "ski"
        if re.search(r"amuse|theme|zoo|water park|drive-in|roller|carousel", k): return "amuse"
        if re.search(r"hotel|motel|inn|resort|guest", k): return "business"
        return "recreation"
    if re.search(r"house|dwelling|residential|farmhouse", k): return "house"
    if re.search(r"farm|barn|silo", k): return "farm"
    return "building"
def ne_state(st):
    s = st.lower()
    if "ruin" in s: return "ruins"
    if "brownfield" in s: return "brownfield"
    if re.search(r"disused|out of service|decommission|vacant|permanently closed|fcc|terminated|untouched", s): return "disused"
    if re.search(r"historic|ghost|past producer|prospect|orphaned|name says", s): return "documented"
    return "abandoned"
def ne_label(kind, st):
    k = kind.strip()
    s = st.lower()
    if s.startswith("fcc"): return "Tower: " + st[0].lower() + st[1:]
    word = {"tagged abandoned": "Abandoned", "abandoned": "Abandoned", "tagged disused": "Disused", "tagged ruins": "Ruined", "ruins": "Ruined",
            "permanently closed": "Closed", "vacant storefront": "Vacant", "out of service": "Out-of-service", "decommissioned": "Decommissioned"}.get(s)
    if word: return f"{word} {k}" if k and k != "ruins" else (word if word != "Ruined" else "Ruins")
    return (k[:1].upper() + k[1:] + f" ({st})") if k else st[:1].upper() + st[1:]
SRCURL = {"OpenStreetMap": "https://www.openstreetmap.org/", "Wikidata": "https://www.wikidata.org/wiki/", "USGS MRDS": "https://mrdata.usgs.gov/mrds/show-mrds.php?dep_id=",
          "MSHA": "https://www.msha.gov/data-and-reports/mine-data-retrieval-system", "FCC ASR": "https://wireless2.fcc.gov/UlsApp/AsrSearch/asrRegistration.jsp?regKey=",
          "Quebec MRNF": "https://gq.mines.gouv.qc.ca/", "Nova Scotia DNRR": "https://novascotia.ca/natr/meb/abandoned-mines/"}
def ne_src(src, ref):
    if src == "OpenStreetMap" and re.match(r"^[nwr]\d+$", ref or ""):
        return "https://www.openstreetmap.org/" + {"n": "node", "w": "way", "r": "relation"}[ref[0]] + "/" + ref[1:]
    if src == "Wikidata" and (ref or "").startswith("Q"): return "https://www.wikidata.org/wiki/" + ref
    if src == "USGS MRDS" and ref: return SRCURL[src] + ref
    return SRCURL.get(src, "")
n0 = Counter()
for r, rf in zip(P["rows"], RF["rows"]):
    lat, lon = r[fi["lat"]], r[fi["lon"]]
    if CORE.contains(Point(lon, lat)): n0["in core"] += 1; continue
    cat = PC[r[fi["cat"]]]; kind = KINDS[r[fi["kind"]]] if r[fi["kind"]] is not None else ""; st = STATS[r[fi["status"]]] if r[fi["status"]] is not None else "abandoned"
    src = SRCN[r[fi["src"]]]; ref = r[fi["ref"]] or ""; note = r[fi["note"]] or ""
    s = {"i": f"ne{src[:3]}{ref or round(lat*1e5)}", "a": round(lat, 5), "o": round(lon, 5), "c": CI[ne_cat(cat, kind)], "s": SI[ne_state(st)],
         "l": ne_label(kind, st), "n": r[fi["name"]] or "", "cd": 0, "lp": 1 if r[fi["guess"]] else 0, "sz": 4,
         "x": {"Source": src + (f" ({ref})" if ref and src not in ("OpenStreetMap", "Wikidata") else ""), "Status in source": st, "Note": note or None,
               "Position": "Approximate: the record gives only a rough location" if r[fi["guess"]] else None},
         "src": ne_src(src, ref)}
    s["x"] = {k: v for k, v in s["x"].items() if v}
    if src == "Wikidata" and ref.startswith("Q"): s["q"] = ref
    if rf:
        tier, score, w, c, su, sh, hz = rf
        s["r"], s["rs"], s["rf"] = tier, score, {"sub": [w, c, su, sh], **({"h": [RF["hazards"][h] for h in hz]} if hz else {})}
    else:
        s["r"], s["rs"] = 5, 0
    n0["added" if add(s) else "outside regions"] += 1
print("Northeast layer:", dict(n0))

# ---------------- Overture closed places ----------------
NIGHT = {"bar", "lounge", "nightlife_venue", "dance_club", "adult_entertainment_venue", "casino", "brewery", "music_venue", "pub", "karaoke", "hookah_lounge"}
DROP = {"atm", "shipping_or_delivery_service", "financial_service", "corporate_or_business_office", "real_estate_service", "professional_service", "b2b_service",
        "legal_service", "attorney_or_law_firm", "travel_service", "technical_service", "home_service", None}
K = math.cos(math.radians(42))
def xy(lat, lon): return (lon * 111.32 * K, lat * 110.57)
def toks(s): return set(re.findall(r"[a-z0-9]{3,}", (s or "").lower())) - {"the", "and", "inc", "llc"}
n1 = Counter()
named = defaultdict(list)
for reg, L in sites.items():
    for s in L: named[reg].append(s)
trees = {reg: (cKDTree([xy(s["a"], s["o"]) for s in L]), [toks(s["n"]) for s in L]) for reg, L in named.items() if L}
for oid, nm, cat, conf, lat, lon, addr, town, srcs, upd in duckdb.connect().execute("""SELECT id, name, cat, confidence, lat, lon, addr, town, srcs, upd
        FROM read_parquet(""" + FSQ_SRC('ne/raw/closed.parquet') + """, union_by_name=true) WHERE NOT list_has_all(['BrightQuery','Overture'], list_distinct(srcs))""").fetchall():
    if cat in DROP or not nm: n1["skipped type"] += 1; continue
    if CORE.contains(Point(lon, lat)): n1["in core"] += 1; continue
    k = county_of(lat, lon)
    if k is None: continue
    reg = counties[k]["reg"]; tn = toks(nm)
    if reg in trees and tn and any(tn <= trees[reg][1][j] for j in trees[reg][0].query_ball_point(xy(lat, lon), 0.08)): n1["already mapped"] += 1; continue
    src_ = sorted(set(srcs) - {"Overture", "Overture-signals"}); last = max([u for u in (upd or []) if u] or [""])[:10]
    sites[reg].append({"i": "ov" + oid[:16], "a": round(lat, 5), "o": round(lon, 5), "c": CI.get(__import__("kinds").subcat(cat, nm) or "closedbiz", CI["closedbiz"]), "s": SI["disused"], "k": k,
                       "l": "Closed " + (cat or "business").replace("_", " "), "n": nm, "cd": 6, "lp": 0, "sz": 4, "r": 5, "rs": 0,
                       "x": {"Listing": f"Marked permanently closed in Overture Maps (from {', '.join(src_)})" + (f"; record updated {last}" if last else ""),
                             **({"Address": ", ".join(v for v in (addr, town) if v)} if (addr or town) else {}),
                             "Note": "A closed listing means the business left. The space may already hold a new tenant, or the listing may be wrong."},
                       "src": "https://docs.overturemaps.org/guides/places/"})
    n1["added"] += 1
print("Overture closed:", dict(n1))

# ---------------- EPA, FUDS, dams, retired plants, explorer lists ----------------
def put(s, tag, n):
    if CORE.contains(Point(s["o"], s["a"])): return
    s.setdefault("cd", 0); s.setdefault("lp", 0); s.setdefault("sz", 4); s.setdefault("r", 5); s.setdefault("rs", 0)
    if add(s): n[tag] += 1
n2 = Counter()
for f in json.load(open("ne/raw/npl.json"))["features"]:
    a = f["attributes"]; g = f.get("geometry") or {}
    if g.get("y") is None: continue
    put({"i": "npl" + a["Site_EPA_ID"], "a": round(g["y"], 5), "o": round(g["x"], 5), "c": CI["contam"], "s": SI["documented"],
         "l": f"Superfund (NPL) site, {a.get('Status') or 'status not given'}", "n": (a["Site_Name"] or "").title(),
         "x": {k: v for k, v in {"EPA status": a.get("Status"), "Hazard ranking score": a.get("Site_Score"), "Town": a.get("City")}.items() if v},
         "src": a.get("Site_Progress_Profile") or "https://www.epa.gov/superfund"}, "Superfund", n2)
for r in json.load(open("ne/raw/acres.json")):
    put({"i": f"acr{r['PROPERTY_ID']}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["brownfield"], "s": SI["documented"],
         "l": "EPA-funded brownfield property", "n": (r.get("PROPERTY_NAME") or "Brownfield property").strip().title(),
         **({"x": {"Address": ", ".join(v.strip().title() for v in (r.get("ADDRESS1"), r.get("CITY")) if v)}} if r.get("ADDRESS1") or r.get("CITY") else {}),
         "src": "https://www.epa.gov/brownfields"}, "EPA brownfields", n2)
for r in csv.DictReader(open("raw/haz/fuds_points.csv", encoding="utf-8-sig")):
    try: lat, lon = float(r["Latitude (dd)"]), float(r["Longitude (dd)"])
    except ValueError: continue
    if not (37.8 < lat < 49.7 and -80.6 < lon < -59.5): continue
    put({"i": "fuds" + r["FUDS Unique Property Number"], "a": round(lat, 5), "o": round(lon, 5), "c": CI["military"], "s": SI["documented"],
         "l": "Formerly used defense site (FUDS)", "n": (r["Feature Name"] or "Former defense site").title(),
         "x": {k: v for k, v in {"Eligibility": r.get("Eligibility of FUDS Property"), "Status": r.get("Property Status"),
                                 "History": (r.get("Feature Description") or "")[:400] or None,
                                 "Hazard": "Possible unexploded ordnance or contamination. Do not dig or pick up metal objects."}.items() if v},
         "src": r.get("Link to Executive Management System Management Action Plan") or "https://fudsportal.usace.army.mil/"}, "FUDS", n2)
with open("raw/nid/nation.csv", encoding="utf-8-sig") as fh:
    next(fh)
    for r in csv.DictReader(fh):
        if r.get("State") not in ("Maryland", "Delaware", "District of Columbia", "Pennsylvania", "New York", "Connecticut", "Rhode Island", "Massachusetts", "Vermont", "New Hampshire", "Maine"): continue
        cond_ = r.get("Condition Assessment"); op = r.get("Operational Status") or ""; yr = r.get("Year Completed") or ""
        old = yr.isdigit() and int(yr) < 1900
        if not (cond_ in ("Poor", "Unsatisfactory") or (op and op not in ("Normal Operations", "Not Applicable")) or old): continue
        try: lat, lon = float(r["Latitude"]), float(r["Longitude"])
        except ValueError: continue
        put({"i": "nid" + r["NID ID"], "a": round(lat, 5), "o": round(lon, 5), "c": CI["water"], "s": SI["documented"],
             "l": ("Dam in " + cond_.lower() + " condition") if cond_ in ("Poor", "Unsatisfactory") else ("Dam built " + yr if old else "Dam, " + op.lower()),
             "n": (r.get("Dam Name") or "Dam").title(),
             "x": {k: v for k, v in {"Built": yr, "Purpose": r.get("Primary Purpose"), "Condition": cond_, "Status": op,
                                     "Hazard potential": r.get("Hazard Potential Classification"), "Stream": r.get("River or Stream Name")}.items() if v},
             "src": "https://nid.sec.usace.army.mil/"}, "dams", n2)
for r in json.load(open("ne/raw/retired_plants.json")):
    fuels = r.get("fuels") or ""
    if r.get("retired", 0) < r.get("gens", 0) and re.search(r"solar|storage|wind", r.get("fuels_retired") or ""): continue
    if (r.get("mw") or 0) < 5 or re.fullmatch(r"(solar|other|storage)(, (solar|other|storage))*", fuels): continue
    put({"i": f"eia{r['id']}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["power"], "s": SI["disused"],
         "l": (f"Power plant with retired units ({r.get('fuels_retired') or 'fuel unknown'}); newer units still run" if r.get("retired", 0) < r.get("gens", 0)
               else "Retired power plant" + (f" ({fuels})" if fuels else "")), "n": r["name"],
         "x": {"Capacity": f"{r['mw']:.0f} MW", **({"Retired": f"{r['retired']} of {r['gens']} generators, {round(r.get('mw_retired') or 0)} MW",
               "Note": "Part of the site is an operating power plant. Retired buildings may stand next to live equipment."} if r.get("retired", 0) < r.get("gens", 0) else {}),
               "Last generator retired": (r.get("last_retired") or "")[:4] or None, "Town": r.get("city")},
         "src": "https://www.eia.gov/electricity/data/eia860/"}, "retired plants", n2)
if os.path.exists("raw/gmaps/gmaps_lists.csv"):
    for r in csv.DictReader(open("raw/gmaps/gmaps_lists.csv")):
        if r["lat"] in ("", "None"): continue
        lat, lon = float(r["lat"]), float(r["lon"])
        nm = r["name"]; plain = re.match(r"^(dropped pin|[-\d.,\s]+|\d+°.*)$", nm, re.I) or re.match(r"^\d+\s", nm)
        put({"i": f"lst{round(lat*1e5)}_{round(lon*1e5)}", "a": round(lat, 5), "o": round(lon, 5), "c": CI["list"], "s": SI["abandoned"], "cd": 6,
             "l": "Saved as abandoned in a shared explorer list", "n": (r["addr"].split(",")[0] if plain and r["addr"] else ("Unnamed spot on an explorer list" if plain else nm)),
             "x": {"Listed in": "A shared explorer list (Google Maps). Explorers saved this spot as abandoned; it has not been checked against records.",
                   **({"Address": r["addr"]} if r["addr"] and not re.match(r"^[-\d.,\s]+$", r["addr"]) else {}),
                   "Check": "Many pins are private homes or still-active sites. Look at current satellite and street imagery before treating it as abandoned."}}, "explorer lists", n2)
print("other sources:", dict(n2))

# ---------------- research: Wikidata items and Wikipedia category members ----------------
n3 = Counter()
haveQ = {s.get("q") for L in sites.values() for s in L if s.get("q")}
def wd_cat(t):
    t = (t or "").lower()
    if re.search(r"\bcaves?\b|cavern|rock shelter", t): return "cave"
    if re.search(r"tunnel", t): return "transport"
    if re.search(r"ammunition|arsenal|army installation", t): return "military"
    if re.search(r"formerly utilized|nuclear|uranium", t): return "industry"
    if re.search(r"masonic|odd fellows|grange|clubhouse|elks", t): return "institution"
    if re.search(r"\bcastles?\b|château", t): return "mansion"
    if re.search(r"skating rink|roller rink|ice rink|bowling|trampoline|arcade|water park|recreation center|community center|gymnasium|health club|sports venue|arena\b", t): return "amuse"
    if re.search(r"ghost town|abandoned village|deserted|former settlement|destroyed|demolished", t): return "lost"
    if re.search(r"psychiatric|mental|asylum|sanatori|hospital|infirmary|almshouse|poorhouse|orphan", t): return "hospital"
    if re.search(r"school|college|university|academy|seminary", t): return "school"
    if re.search(r"prison|jail|penitentiary|reformatory|courthouse|post office|library|police|fire station", t): return "civic"
    if re.search(r"church|chapel|synagogue|temple|monastery|convent|abbey|mosque", t): return "church"
    if re.search(r"shopping|mall|department store|plaza", t): return "business"
    if re.search(r"amusement|theme park|zoo|aquarium|water park|carousel|roller", t): return "amuse"
    if re.search(r"ski", t): return "ski"
    if re.search(r"hotel|resort|motel|inn|lodge|casino|summer camp|camp", t): return "recreation"
    if re.search(r"airport|aerodrome|airfield|station|railway|railroad|bridge|lighthouse|tunnel|canal|ferry|subway|trolley", t): return "transport"
    if re.search(r"fort|battery|military|armory|missile|radar|nike|barracks|naval|air force", t): return "military"
    if re.search(r"power station|power plant|generating", t): return "power"
    if re.search(r"dam|reservoir|waterworks|mill pond", t): return "water"
    if re.search(r"mine|quarry|colliery|pit", t): return "mine"
    if re.search(r"mill|factory|plant|furnace|works|brewery|distillery|tannery|foundry|forge|kiln", t): return "industry"
    if re.search(r"mansion|estate|manor|villa", t): return "mansion"
    if re.search(r"house|farmhouse|cottage|cabin", t): return "house"
    if re.search(r"farm|barn", t): return "farm"
    if re.search(r"theat|cinema|movie|stadium|arena|ballroom|park|pool|golf|race|club", t): return "recreation"
    if re.search(r"restaurant|store|shop|diner|bank|bar$|garage|gas station", t): return "business"
    return "building"
SKIPWD = re.compile(r"municipality|township|territorial|former entity|^business$|company|organization|county|borough|city|census|art gallery|record label|newspaper|band|team|club$|league|political|ship$|aircraft|vessel|locomotive|person|human|electoral|school district|parish$|diocese", re.I)
if os.path.exists("ne/raw/wikidata.json"):
    by = defaultdict(list)
    for r in json.load(open("ne/raw/wikidata.json")): by[r["i"]].append(r)
    for uri, rs in by.items():
        q = uri.rsplit("/", 1)[-1]
        if q in haveQ: n3["Wikidata already mapped"] += 1; continue
        types = sorted({r.get("typeLabel", "") for r in rs if r.get("typeLabel")})
        if not types or all(SKIPWD.search(t) for t in types): n3["Wikidata skipped type"] += 1; continue
        m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", rs[0]["c"])
        if not m: continue
        lon, lat = float(m.group(1)), float(m.group(2)); nm = rs[0].get("iLabel", "")
        if re.fullmatch(r"Q\d+", nm): continue
        end = (rs[0].get("end") or "")[:4]; state = next((r["stateLabel"] for r in rs if r.get("stateLabel")), "")
        cat = wd_cat(" ".join(types) + " " + nm)
        stt = "ruins" if "ruin" in (state + " ".join(types)).lower() else ("abandoned" if "abandon" in state.lower() else "documented")
        lab = (types[0][:1].upper() + types[0][1:]) + (f", closed or demolished {end}" if end and end[0] in "12" else (f" ({state})" if state else ""))
        art = next((r["art"] for r in rs if r.get("art")), None)
        put({"i": "wd" + q, "q": q, "a": round(lat, 5), "o": round(lon, 5), "c": CI[cat], "s": SI[stt], "l": lab, "n": nm, "cd": 5 if re.search(r"demolish|destroyed", state + " " + " ".join(types), re.I) else 0,
             "x": {k: v for k, v in {"Wikidata type": ", ".join(types[:4]), "Closed, dissolved or demolished": end or None, "State of use": state or None}.items() if v},
             "src": art or ("https://www.wikidata.org/wiki/" + q)}, "Wikidata", n3)
seen_t = set()
for fn in ("ne/w/raw/wiki.json", "ne/w0/raw/wiki.json", "ne/w1/raw/wiki.json", "ne/w2/raw/wiki.json", "ne/w3/raw/wiki.json", "ne/w4/raw/wiki.json", "ne/w5/raw/wiki.json"):
    if not os.path.exists(fn): continue
    for r in json.load(open(fn)):
        if r["t"] in seen_t: continue
        seen_t.add(r["t"]); c_ = r["cat"]
        if "National Register of Historic Places" in c_: continue  # listed buildings are not necessarily disused
        if re.search(r"^(Sports venues|Amusement parks|Water parks) in", c_): continue  # operating venues are not decay
        if re.search(r"Tunnels in|Railroad tunnels in", c_) and not re.search(r"abandon|former|disused|defunct", (r.get("d") or "") + r["t"], re.I): continue
        cat = wd_cat(c_ + " " + r["t"] + " " + r.get("d", ""))
        if "Ghost towns" in c_ or "Former populated places" in c_: cat = "lost"
        stt = "ruins" if "Ruins" in c_ else "documented"
        cdv = 5 if "Demolished" in c_ else 0
        if re.search(r"Masonic|Odd Fellows|Grange|Clubhouse|Elks|Armories|Castles in|Caves of|Show caves", c_): cdv = CDN.get("Condition not verified", 6) if "CDN" in globals() else 6
        put({"i": "wp" + re.sub(r"\W", "", r["t"])[:40], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[stt], "cd": cdv,
             "l": "Historic lodge or club building (use not checked)" if re.search(r"Masonic|Odd Fellows|Grange|Clubhouse|Elks", c_) else re.sub(r" in (the United States|New York \(state\)|[A-Z][\w .,]+)$", "", c_).rstrip("s").replace("Defunct ", "Former ").replace("Abandoned buildings and structure", "Abandoned building or structure"),
             "n": r["t"], "x": {k: v for k, v in {"Wikipedia category": c_, "Description": r.get("d") or None}.items() if v},
             "src": "https://en.wikipedia.org/wiki/" + r["t"].replace(" ", "_")}, "Wikipedia", n3)
print("research:", dict(n3))

# ---------------- status records: city vacancy/demolition lists (raw/status.json) and news reports (raw/news) ----------------
n4 = Counter()
CDN = {c: i for i, c in enumerate(core_meta["cond"])}
KIND = {"vacant": ("house", "vacant", "Limbo: owned, vacant, awaiting a buyer", "Vacant building (city notice)"),
        "inrem": ("house", "vacant", "Unsold at tax or sheriff sale", "Vacant building in tax foreclosure (in rem)"),
        "condemned": ("building", "vacant", "Limbo: owned, vacant, awaiting a buyer", "Condemned building (city record)"),
        "demolition": ("building", "documented", "Slated for demolition", "Slated for demolition")}
if os.path.exists("raw/status.json") and "Slated for demolition" in CDN:
    for r in json.load(open("raw/status.json")):
        if r["city"] not in ("Baltimore", "Pittsburgh"): continue
        cat, stt, cd, lab = KIND[r["kind"]]
        put({"i": f"st{r['kind'][:3]}{round(r['lat']*1e5)}_{round(r['lon']*1e5)}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[stt], "cd": CDN[cd],
             "l": lab, "n": r["addr"], "x": {k: v for k, v in {"Record": r["detail"], "Date": r["date"] or None, "City": r["city"]}.items() if v}, "src": r["src"]}, r["city"] + " " + r["kind"], n4)
NKN = {"demolished": ("documented", "Demolished", "Demolished (news report)"), "slated": ("documented", "Slated for demolition", "Slated for demolition (news report)"),
       "seized": ("documented", "Seized or forfeited", "Seized or forfeited property (news report)"), "sheriff": ("documented", "Condition not verified", "Sheriff or tax sale reported (news report)"),
       "condemned": ("vacant", "Condition not verified", "Condemned building (news report)"), "closing": ("disused", "Condition not verified", "Closed or closing (news report)"),
       "vacant": ("vacant", "Condition not verified", "Vacant building (news report)"), "redevelopment": ("documented", "Condition not verified", "Area in need of redevelopment (news report)")}
for NEWS, TAG in (("raw/news/news_hits.json", "news reports"), ("raw/search/sweep_hits.json", "search sweep"), ("raw/crawl/crawl_hits.json", "link crawl")):
  if not os.path.exists(NEWS) or "Slated for demolition" not in CDN: continue
  for r in json.load(open(NEWS))["hits"]:
        stt, cd, lab = NKN[r["kind"]]
        put({"i": f"news{round(r['lat']*1e5)}_{round(r['lon']*1e5)}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["building"], "s": SI[stt], "cd": CDN[cd],
             "l": lab, "n": r.get("name") or r["addr"].split(",")[0].title(), "x": {"News": "; ".join(f"{x['title']} ({x['site']}, {x['date']})" for x in r["reports"][:3]),
             "Note": ("Coordinates written on an explorer or history page found by the link crawl. Read the page before relying on it." if r.get("coords") else "Found by matching an address and a status word in the same sentence of a news report. Read the report before relying on it.")},
             "src": r["reports"][0]["link"]}, TAG, n4)

# New York liquor licenses surrendered with no active license at the address (fetch_liquor.py)
LQK = {"Cabaret": ("nightlife", "Closed cabaret or nightclub"), "Night Club": ("nightlife", "Closed nightclub"), "Tavern": ("nightlife", "Closed tavern"), "Bottle Club": ("nightlife", "Closed bottle club"),
      "Restaurant": ("nightlife", "Closed bar or tavern"), "Restaurant Brewer": ("nightlife", "Closed brewpub"), "Club": ("institution", "Closed club (liquor license surrendered)"),
      "Summer Club": ("institution", "Closed summer club"), "Catering Establishment": ("business", "Closed catering hall"), "Hotel": ("recreation", "Closed hotel bar or hotel"),
      "Summer Hotel": ("recreation", "Closed summer hotel"), "Summer Hotel Liquor": ("recreation", "Closed summer hotel"), "Golf Club": ("recreation", "Closed golf club"),
      "Golf Venue": ("recreation", "Closed golf venue"), "Legitimate theatre": ("recreation", "Closed theatre"), "Bowling": ("amuse", "Closed bowling alley")}
if os.path.exists("raw/liquor/ny_closed.json") and "nightlife" in CI:
    for r in json.load(open("raw/liquor/ny_closed.json"))["rows"]:
        cat, lab = next((v for k_, v in LQK.items() if r["type"].startswith(k_)), ("nightlife", "Closed bar or club"))
        put({"i": "nysla" + re.sub(r"\W", "", r["id"]), "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI["disused"], "cd": CDN["Condition not verified"], "lp": 0,
             "l": lab, "n": r["name"] or r["addr"], "x": {"License": f"New York {r['type']} license" + (f" first issued {r['first']}" if r["first"] else "") + f", surrendered (listed inactive; expiry date {r['expired']})",
             "Address": f"{r['addr']}, {r['city']}", "Note": "No license is active at this address now. A surrendered license means the licensee gave it up; the building may hold a business under a new name."},
             "src": "https://data.ny.gov/d/6dg3-2z7i"}, "NY liquor licenses", n4)
MKN = {"nightlife": ("nightlife", "Bar, nightclub, strip club or adult venue"), "shop": ("shop", "Bookstore, video, game, record or collector shop"), "market": ("shop", "Flea market or marketplace"), "theatre": ("theatre", "Theater or cinema"), "daycare": ("daycare", "Daycare or preschool"), "adult": ("nightlife", "Adult store"), "warehouse": ("warehouse", "Warehouse"), "lab": ("lab", "Laboratory, research site or observatory"), "sport": ("recreation", "Former sports ground, golf course, pool or track"), "unfinished": ("building", "Unfinished building (construction stopped)"), "tower": ("power", "Disused tower or mast"), "collection": ("collection", "Museum, library, archive or gallery"), "worship": ("church", "Church, chapel, convent or other religious building"), "camp": ("youth", "Youth, scout or church camp"), "lodge": ("institution", "Lodge, club or social hall"), "bunker": ("military", "Bunker"), "cave": ("cave", "Cave entrance"), "castle": ("mansion", "Castle"), "rink": ("amuse", "Roller or ice rink"), "waterpark": ("amuse", "Water park"),
       "play": ("amuse", "Play center, arcade or trampoline park"), "bowling": ("amuse", "Bowling alley"), "gym": ("amuse", "Gym or health club"), "rec": ("amuse", "Recreation or community center")}
if os.path.exists("raw/more_classes.json") and "cave" in CI:
    for r in json.load(open("raw/more_classes.json")):
        cat, lab = MKN[r["kind"]]; t = r.get("tags") or {}; life = r.get("life")
        if r["kind"] not in ("cave", "castle", "bunker") and not life: continue
        if life in ("demolished", "razed"): stt, cd, lab = "documented", "Demolished", "Former " + lab.lower() + " (demolished)"
        elif r.get("ruins"): stt, cd, lab = "ruins", "Partly demolished or burned", lab + " ruins"
        elif life == "abandoned": stt, cd, lab = "abandoned", "Standing, abandoned", "Abandoned " + lab.lower()
        elif life == "historic": stt, cd = "documented", "Condition not verified"
        elif life: stt, cd, lab = "disused", "Condition not verified", ("Former " if r["src"] == "wikidata" else "Disused ") + lab.lower()
        elif r["kind"] == "cave": stt, cd = "documented", "As mapped in OpenStreetMap" if r["src"] == "osm" else "Condition not verified"
        else: stt, cd, lab = "documented", "Condition not verified", lab + " (use and condition not checked)"
        src = t.get("article") or (f"https://www.wikidata.org/wiki/{r['id']}" if r["src"] == "wikidata" else f"https://www.openstreetmap.org/{ {'n':'node','w':'way','r':'relation'}[r['id'][0]] }/{r['id'][1:]}")
        put({"i": f"mc{r['id']}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[stt], "cd": CDN[cd], "l": lab, "n": r.get("name") or "",
             "x": {k: v for k, v in {"Type": t.get("type"), "Closed or demolished": t.get("end") or t.get("end_date"), "Access": t.get("access"),
                   "Note": "Cave entrances can be on private land and many are closed to protect bats; stay out of gated caves." if r["kind"] == "cave" else None}.items() if v},
             "src": src}, "more classes: " + r["kind"], n4)
# Closed and demolished movie theaters (Cinema Treasures, harvest app step "Closed theaters"; December 2026)
def ct_rec(r):
    if r.get("lat") is None: return None
    dem = (r.get("status") or "").lower().startswith("demol"); di = "drive" in (r.get("name") or "").lower()
    kind = "drive-in theater" if di else "movie theater"
    return {"i": "ct" + r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["theatre"], "s": SI["documented" if dem else "disused"],
            "cd": CDN["Demolished" if dem else "Condition not verified"], "lp": 0, "l": ("Demolished " if dem else "Closed ") + kind, "n": r.get("name") or "",
            "x": {k: v for k, v in {"Address": r.get("address"), "Screens": r.get("screens"), "Listing": "Cinema Treasures lists it as " + (r.get("status") or "closed").lower()}.items() if v},
            "src": r["url"]}
if os.path.exists("raw/theaters/cinema_treasures.json") and "theatre" in CI:
    for r in json.load(open("raw/theaters/cinema_treasures.json", encoding="utf-8")):
        rec = ct_rec(r)
        if rec: rec.pop("lp"); put(rec, "Cinema Treasures", n4)
# New York public parcels with buildings (fetch_ny_public.py): the match for New Jersey's class 15C layer
NYOWN = {"1": "the federal government", "2": "New York State", "3": "the county", "4": "the city", "5": "the town", "6": "the village",
         "7": "a public body", "9": "a school district"}
def ny_rule(pc):
    c = pc[:1]; n = int(pc[:3]) if pc[:3].isdigit() else 0
    if c == "2": return "house", "House owned by {o}: often taken for unpaid taxes or bought out", True
    if c == "3": return "building", "Public lot listed as vacant land, with a building or other improvement", n in (312, 322, 331, 341)
    if c == "4": return "closedbiz", "Commercial building owned by {o}", False
    if c == "7": return "industry", "Industrial building owned by {o}", False
    if c == "1": return "farm", "Farm buildings on land owned by {o}", False
    if n in (581, 582, 583): return "youth" if n == 581 else "camp", "Camp or resort owned by {o}", False
    if c == "5": return "recreation", "Recreation building owned by {o}", False
    if c == "9": return "preserve", "Building on forest or park land owned by {o}", False
    return None
NYPERSON = re.compile(r"(?!(us|usa|village|city|town|county|state)\b)[A-Za-z'\-]+, ?[A-Za-z'\-]+( [A-Z]\.?)?( & .*)?", re.I)  # looks like "Surname, First name"
NYPUB = re.compile(r"(\bstate\b|people of|count(y|ies)|\bcity\b|\btown(ship)?\b|village|united,? states|^usa|^us\b|^u ?s |\bschools?\b|\bsch\b|\bdist(rict)?\b|\bcsd\b|boces|education|authority|\bboard|commission|department|dept|agency|\bhud\b|secretary of|corp(oration)? of|housing|\bport\b|library|\bfire\b|water|sewer|\bparks?\b|land bank|development|community deve|urban renewal|\bpower\b|transit|thruway|canal|universit|suny|cuny|federal|postal|post office|govern|goverment|municipal|\bnys\b|\bnyc\b|dormitory|fish (&|and) wildlife|seashore|services? administration|national|enlarged|nation\b|central)", re.I)
n5 = Counter()
if os.path.exists("raw/nypub/nypub.json") and "public" in CI:
    for a in json.load(open("raw/nypub/nypub.json")):
        r = ny_rule(str(a.get("PROP_CLASS") or ""))
        if not r: continue
        own = (a.get("NYS_NAME") or a.get("PRIMARY_OWNER") or "").strip()
        if not NYPUB.search(own) or NYPERSON.fullmatch(own): n5["skipped: owner name not a public body"] += 1; continue  # owner type mislabelled; never show a private name
        cat, lab, empty = r; o = NYOWN.get(str(a.get("OWNER_TYPE")), "a public body")
        bv = (a.get("TOTAL_AV") or 0) - (a.get("LAND_AV") or 0); town = (a.get("CITYTOWN_NAME") or a.get("MUNI_NAME") or "").title()
        x = {"Tax record": f"Property class {a.get('PROP_CLASS')}, {a.get('USED_AS_DESC') or 'no stated use'}; tax map {a.get('PRINT_KEY')}, {town}",
             "Owner": f"{own.title()} ({o})",
             "Building value": f"${bv:,.0f} assessed" + (" (low; often an old house, barn or shed)" if bv < 50000 else ""),
             "Built": str(a["YR_BLT"]) if (a.get("YR_BLT") or 0) > 1600 else None, "Style": a.get("BLDG_STYLE_DESC") or None,
             "Land": f"{a['CALC_ACRES']:.2f} acres" if a.get("CALC_ACRES") else None, "Address": (a.get("PARCEL_ADDR") or "").title() or None,
             "Check": "Public ownership is certain; vacancy is not. Staff houses, leases and offices are common. Check imagery and the town before treating it as empty. Public land is not open to enter."}
        put({"i": "nyp" + str(a.get("SWIS_SBL_ID") or a.get("OBJECTID")), "a": round(a["lat"], 5), "o": round(a["lon"], 5), "c": CI["public"],
             "s": SI["vacant" if empty else "documented"], "cd": CDN["Limbo: owned, vacant, awaiting a buyer" if empty else "Condition not verified"],
             "l": lab.format(o=o), "n": (a.get("PARCEL_ADDR") or "").title() or f"Tax map {a.get('PRINT_KEY')}, {town}",
             **({"A": round(a["CALC_ACRES"], 2)} if a.get("CALC_ACRES") else {}), "x": {k: v for k, v in x.items() if v},
             "src": "https://data.gis.ny.gov/datasets/sharegisny::nys-tax-parcels-public"}, "NY public: " + cat, n5)
    print("NY public parcels:", dict(n5))
CK2 = {"bank": ("business", "Closed bank branch"), "civic": ("civic", "Former civic building"), "lodge": ("institution", "Former lodge or club"), "tunnel": ("transport", "Abandoned tunnel")}
if os.path.exists("raw/civic.json"):
    for r in json.load(open("raw/civic.json")):
        cat, lab = CK2[r["kind"]]; t = r.get("tags") or {}
        if r["kind"] == "civic" and t.get("Former use"): lab = "Former " + t["Former use"].replace("townhall", "town hall")
        if r["kind"] == "tunnel": lab = "Abandoned " + (t.get("Type") or "tunnel")
        stt = "abandoned" if r.get("life") == "abandoned" and r["src"] != "fdic" else "disused"
        x = {k: v for k, v in t.items() if v}
        if r["src"] == "fdic": x["Note"] = "FDIC records the branch as closed and no bank uses the address today. The building may since have a new non-bank use."
        put({"i": "cv" + r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[stt], "cd": CDN["Condition not verified"], "l": lab, "n": r.get("name") or "", "x": x,
             "src": "https://banks.data.fdic.gov/bankfind-suite/oscr" if r["src"] == "fdic" else f"https://www.openstreetmap.org/{ {'n':'node','w':'way','r':'relation'}[r['id'][0]] }/{r['id'][1:]}"},
            "civic: " + r["kind"], n4)
if os.path.exists("raw/facilities.json"):
    for r in json.load(open("raw/facilities.json")):
        t = r.get("tags") or {}
        if r["kind"] == "school": cat, lab = "school", "Closed public " + (t.get("Type") or "school")
        else: cat, lab = "hospital", "Closed " + (t.get("Type") or "hospital") + (f" ({t.get('Medicare certification ended', '')[:4]})" if t.get("Medicare certification ended") else "")
        put({"i": r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI["disused"], "cd": CDN["Condition not verified"], "l": lab, "n": r.get("name") or "",
             "x": {**{k: v for k, v in t.items() if v}, "Note": "The building may since have been reused or demolished."}, "src": r["link"]}, "facilities: " + r["kind"], n4)
if os.path.exists("raw/wrecks.json") and "wreck" in CI:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import wreck_rules
    for r in json.load(open("raw/wrecks.json")):
        rec = wreck_rules.record(r, CI, SI, CDN); rec.pop("lp", None)
        put(rec, "wrecks: " + r["kind"], n4)
print("status:", dict(n4))

# ---------------- write each region ----------------
LAKES = [shape(f["geometry"]).buffer(0) for f in json.load(open("ne/raw/ne_10m_lakes.geojson"))["features"]]
RIVERS = [shape(f["geometry"]) for f in json.load(open("ne/raw/ne_10m_rivers_lake_centerlines.geojson"))["features"]]
PARKS = [(shape(f["geometry"]).buffer(0), f["properties"].get("name") or f["properties"].get("unit_name") or "") for f in json.load(open("ne/raw/ne_10m_parks_and_protected_lands_area.geojson"))["features"]]
ROADS = [(shape(f["geometry"]), f["properties"].get("type") or "") for f in json.load(open("ne/raw/ne_10m_roads.geojson"))["features"]
         if (f["properties"].get("continent") == "North America") and f["properties"].get("type") in ("Major Highway", "Secondary Highway")]
RAIL = json.load(open(f"{VAP}/data/ne/rail.json"))["rows"]
def ll_poly(g):  # shapely lon/lat -> [[ [lat,lon], ... ] rings] list per polygon
    out = []
    for p in (g.geoms if isinstance(g, MultiPolygon) else [g] if isinstance(g, Polygon) else []):
        if p.is_empty: continue
        out.append([[[round(y, 5), round(x, 5)] for x, y in p.exterior.coords]] + [[[round(y, 5), round(x, 5)] for x, y in r.coords] for r in p.interiors])
    return out
def ll_lines(g):
    if g.is_empty: return []
    gs = getattr(g, "geoms", [g]); out = []
    for x in gs:
        if isinstance(x, LineString) and len(x.coords) > 1: out.append([[round(b, 5), round(a, 5)] for a, b in x.coords])
        elif hasattr(x, "geoms"): out += ll_lines(x)
        elif isinstance(x, Polygon): out += ll_lines(x.boundary)
    return out
built = core_meta.get("built")
for reg in REG:
    C = [c for c in counties if c["reg"] == reg]; cidx = {id(c): i for i, c in enumerate(C)}
    gmap = {gi: cidx[id(c)] for gi, c in enumerate(counties) if c["reg"] == reg}
    S = sites[reg]
    for s in S: s["k"] = gmap[s["k"]]
    # drop exact repeats (same spot and same name)
    seen = set(); out = []
    for s in S:
        key = (round(s["a"], 3), round(s["o"], 3), re.sub(r"\W", "", s.get("n", "").lower())) if s.get("n") else (s["a"], s["o"], s["i"])
        if key in seen: continue
        seen.add(key); out.append(s)
    S = out
    U = unary_union([c["poly"] for c in C]).simplify(0.002)
    x0, y0, x1, y1 = U.bounds; frame = [round(y0 - 0.3, 3), round(x0 - 0.3, 3), round(y1 + 0.3, 3), round(x1 + 0.3, 3)]
    bb = box(x0 - 0.3, y0 - 0.3, x1 + 0.3, y1 + 0.3)
    stu = defaultdict(list)
    for c in C: stu[c["st"]].append(c["poly"])
    base_ = {"frame": frame, "region": ll_poly(U), "land": ll_poly(U),
             "water": [p for g in LAKES if g.intersects(bb) for p in ll_poly(g.intersection(U.buffer(0.05)))],
             "parks": [p for g, _ in PARKS if g.intersects(U) for p in ll_poly(g.intersection(U))],
             "rivers": [l for g in RIVERS if g.intersects(U) for l in ll_lines(g.intersection(U))],
             "motorway": [l for g, t in ROADS if t == "Major Highway" and g.intersects(U) for l in ll_lines(g.intersection(U))],
             "trunk": [l for g, t in ROADS if t == "Secondary Highway" and g.intersects(U) for l in ll_lines(g.intersection(U))],
             "counties": [l for c in C for l in ll_lines(c["poly"].simplify(0.001).boundary)],
             "states": [l for st, ps in stu.items() for l in ll_lines(unary_union(ps).simplify(0.002).boundary)],
             "countyLabels": [[re.sub(r" (County|Parish)$", "", c["n"]), round(c["poly"].representative_point().y, 3), round(c["poly"].representative_point().x, 3)] for c in C],
             "parkLabels": [[nm, round(g.representative_point().y, 3), round(g.representative_point().x, 3), 1] for g, nm in PARKS if nm and g.intersects(U) and g.area > 0.01]}
    Up = U.buffer(0.01)
    rails = []
    for rid, nm, stt, g in RAIL:
        if len(g) < 2: continue
        mid = g[len(g) // 2]
        if not Up.contains(Point(mid[0], mid[1])) or CORE.contains(Point(mid[0], mid[1])): continue
        rails.append({"i": f"w{rid}", "n": nm, "s": SI["disused"] if stt else SI["abandoned"], "k": "rail", "g": [[b, a] for a, b in g]})
    meta = {**core_meta, "counties": [{"n": c["n"], "st": c["st"], "r": 3} for c in C], "built": built,
            "bounds": [round(y0, 3), round(x0, 3), round(y1, 3), round(x1, 3)]}
    meta["tiers"] = list(core_meta["tiers"]) + ([] if "Not rated" in core_meta["tiers"] else ["Not rated"])
    d = f"ne/{reg}/site/data"; os.makedirs(d, exist_ok=True)
    json.dump({"meta": meta, "sites": S}, open(f"{d}/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
    json.dump(base_, open(f"{d}/base.json", "w"), separators=(",", ":"))
    json.dump({"rails": rails, "roads": []}, open(f"{d}/lines.json", "w"), separators=(",", ":"))
    print(reg, len(C), "counties", len(S), "places", len(rails), "rail lines", Counter(CATS[s["c"]] for s in S).most_common(8))
