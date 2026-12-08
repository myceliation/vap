"""Status records for the core region: city vacancy, condemnation and demolition records (raw/status.json), New Jersey
WARN closing notices for sites where a notice usually means the whole place shuts (hotels, stores, restaurants,
hospitals and care homes, schools, theaters), and hand-checked places (CURATED). Adds three conditions to the
condition list: slated for demolition, seized or forfeited, and unsold at tax or sheriff sale.
Run after add_15c.py and before rate.py; ne_regions.py does the same for the other regions."""
import json, math, os, pickle, re
from collections import Counter
from shapely.geometry import Point
from shapely.strtree import STRtree
from scipy.spatial import cKDTree

NEW_COND = ["Slated for demolition", "Seized or forfeited", "Unsold at tax or sheriff sale"]
d = json.load(open("site/data/sites.json")); meta = d["meta"]; S = d["sites"]
for c in NEW_COND:
    if c not in meta["cond"]: meta["cond"].append(c)
if "cave" not in [k for k, _ in meta["cats"]]: meta["cats"].append(["cave", "Caves and rock shelters"])
if "wreck" not in [k for k, _ in meta["cats"]]: meta["cats"].append(["wreck", "Ship hulks, wrecks, railcars and junkyards"])
if "collection" not in [k for k, _ in meta["cats"]]: meta["cats"].append(["collection", "Museums, libraries, archives and collections"])
if "nightlife" not in [k for k, _ in meta["cats"]]: meta["cats"].append(["nightlife", "Bars, nightclubs, strip clubs and adult venues"])
from kinds import NEW_CATS
for _k, _l in NEW_CATS:   # bookstores, video and collector shops, flea markets; theaters; daycares (December 2026)
    if _k not in [k for k, _ in meta["cats"]]: meta["cats"].append([_k, _l])
for c in meta["cats"]:
    if c[0] == "amuse": c[1] = "Amusement parks, rinks, play centers, gyms and venues"
    if c[0] == "mansion": c[1] = "Mansions, estates and castles"
    if c[0] == "institution": c[1] = "Lodges, clubs and other institutions"
    if c[0] == "civic": c[1] = "Prisons, police, town halls and civic buildings"
CD = {c: meta["cond"].index(c) for c in meta["cond"]}; CI = {k: i for i, (k, _) in enumerate(meta["cats"])}; SI = {k: i for i, k in enumerate(meta["states"])}
for _x in S:   # closed bars and clubs marked by add_layers.py move to their own category
    if _x.pop("_night", 0): _x["c"] = CI["nightlife"]
    _sb = _x.pop("_sub", None)
    if _sb in CI: _x["c"] = CI[_sb]
REGION = pickle.load(open("raw/region.pkl", "rb")); T = STRtree([c["poly"] for c in REGION])
def county(lat, lon):
    p = Point(lon, lat)
    for i in T.query(p):
        if REGION[i]["poly"].contains(p): return int(i)
    return None
K = math.cos(math.radians(40.3))
def xy(a, o): return (o * 111.32 * K, a * 110.57)
tree = cKDTree([xy(s["a"], s["o"]) for s in S]); n = Counter()

KIND = {"vacant": ("house", "vacant", "Limbo: owned, vacant, awaiting a buyer", "Vacant building (city notice)"),
        "inrem": ("house", "vacant", "Unsold at tax or sheriff sale", "Vacant building in tax foreclosure (in rem)"),
        "condemned": ("building", "vacant", "Limbo: owned, vacant, awaiting a buyer", "Condemned building (city record)"),
        "demolition": ("building", "documented", "Slated for demolition", "Slated for demolition")}
def note_or_add(rec, key):
    q = xy(rec["a"], rec["o"]); near = tree.query_ball_point(q, 0.03)
    if near:
        j = min(near, key=lambda j: (tree.data[j][0] - q[0]) ** 2 + (tree.data[j][1] - q[1]) ** 2)
        S[j].setdefault("x", {})["Also recorded as"] = rec["l"] + ": " + "; ".join(str(v) for v in rec["x"].values())
        if rec["cd"] in (CD["Slated for demolition"], CD["Unsold at tax or sheriff sale"]) and S[j].get("cd", 0) in (0, 6): S[j]["cd"] = rec["cd"]
        n[key + " (noted on an existing place)"] += 1; return
    k = county(rec["a"], rec["o"])
    if k is None: return
    rec["k"] = k; S.append(rec); n[key] += 1
if os.path.exists("raw/status.json"):
    for i_, r in enumerate(json.load(open("raw/status.json"))):
        cat, st, cd, lab = KIND[r["kind"]]
        note_or_add({"i": f"st{r['kind'][:3]}{round(r['lat']*1e5)}_{round(r['lon']*1e5)}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[st],
                     "cd": CD[cd], "lp": 0, "l": lab, "n": r["addr"], "x": {k: v for k, v in {"Record": r["detail"], "Date": r["date"] or None, "City": r["city"]}.items() if v},
                     "src": r["src"]}, r["city"] + " " + r["kind"])
# Extra classes (fetch_more_classes.py): caves, castles, and closed rinks, play centers, water parks, bowling alleys, gyms, rec centers
MK = {"sport": ("recreation", "Former sports ground, golf course, pool or track", None), "unfinished": ("building", "Unfinished building (construction stopped)", None), "tower": ("power", "Disused tower or mast", None), "collection": ("collection", "Museum, library, archive or gallery", None), "nightlife": ("nightlife", "Bar, nightclub, strip club or adult venue", None), "shop": ("shop", "Bookstore, video, game, record or collector shop", None), "market": ("shop", "Flea market or marketplace", None), "theatre": ("theatre", "Theater or cinema", None), "daycare": ("daycare", "Daycare or preschool", None), "adult": ("nightlife", "Adult store", None), "warehouse": ("warehouse", "Warehouse", None), "lab": ("lab", "Laboratory, research site or observatory", None), "worship": ("church", "Church, chapel, convent or other religious building", None), "camp": ("youth", "Youth, scout or church camp", None), "lodge": ("institution", "Lodge, club or social hall", None), "bunker": ("military", "Bunker", None), "cave": ("cave", "Cave entrance", "Caves and rock shelters"), "castle": ("mansion", "Castle", None), "rink": ("amuse", "Roller or ice rink", None),
      "waterpark": ("amuse", "Water park", None), "play": ("amuse", "Play center, arcade or trampoline park", None), "bowling": ("amuse", "Bowling alley", None),
      "gym": ("amuse", "Gym or health club", None), "rec": ("amuse", "Recreation or community center", None)}
def more_rec(r):
    cat, lab, _ = MK[r["kind"]]; t = r.get("tags") or {}; life = r.get("life")
    if r["kind"] not in ("cave", "castle", "bunker") and not life: return None
    if life == "demolished" or life == "razed": st, cd, lab = "documented", "Demolished", "Former " + lab.lower() + " (demolished)"
    elif r.get("ruins"): st, cd, lab = "ruins", "Partly demolished or burned", lab + " ruins"
    elif life in ("abandoned",): st, cd, lab = "abandoned", "Standing, abandoned", "Abandoned " + lab.lower()
    elif life == "historic": st, cd = "documented", "Condition not verified"
    elif life: st, cd, lab = "disused", "Condition not verified", ("Former " if r["src"] == "wikidata" else "Disused ") + lab.lower()
    elif r["kind"] == "cave": st, cd = "documented", "As mapped in OpenStreetMap" if r["src"] == "osm" else "Condition not verified"
    else: st, cd, lab = "documented", "Condition not verified", lab + " (use and condition not checked)"
    x = {k: v for k, v in {"Type": t.get("type"), "Closed or demolished": t.get("end") or t.get("end_date"), "Access": t.get("access"),
                           "Note": "Cave entrances can be on private land and many are closed to protect bats; stay out of gated caves." if r["kind"] == "cave" else None,
                           "Description": t.get("description")}.items() if v}
    src = t.get("article") or (f"https://www.wikidata.org/wiki/{r['id']}" if r["src"] == "wikidata" else f"https://www.openstreetmap.org/{ {'n':'node','w':'way','r':'relation'}[r['id'][0]] }/{r['id'][1:]}")
    return {"i": f"mc{r['id']}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[st], "cd": CD[cd], "lp": 0, "l": lab, "n": r.get("name") or "", "x": x, "src": src}
if os.path.exists("raw/more_classes.json"):
    for r in json.load(open("raw/more_classes.json")):
        rec = more_rec(r)
        if rec: note_or_add(rec, "more classes: " + r["kind"])
# Closed and demolished movie theaters (Cinema Treasures, harvest app step "Closed theaters"; December 2026)
def ct_rec(r):
    if r.get("lat") is None: return None
    dem = (r.get("status") or "").lower().startswith("demol"); di = "drive" in (r.get("name") or "").lower()
    kind = "drive-in theater" if di else "movie theater"
    return {"i": "ct" + r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI["theatre"], "s": SI["documented" if dem else "disused"],
            "cd": CD["Demolished" if dem else "Condition not verified"], "lp": 0, "l": ("Demolished " if dem else "Closed ") + kind, "n": r.get("name") or "",
            "x": {k: v for k, v in {"Address": r.get("address"), "Screens": r.get("screens"), "Listing": "Cinema Treasures lists it as " + (r.get("status") or "closed").lower()}.items() if v},
            "src": r["url"]}
if os.path.exists("raw/theaters/cinema_treasures.json") and "theatre" in CI:
    for r in json.load(open("raw/theaters/cinema_treasures.json", encoding="utf-8")):
        rec = ct_rec(r)
        if rec: note_or_add(rec, "Cinema Treasures")

# Wikipedia categories for caves, castles, rinks and water parks (ne/w4, run by wiki.py)
def wcat(t):
    t = t.lower()
    if re.search(r"tunnel", t): return "transport"
    if re.search(r"ammunition|arsenal|army installation|armor(y|ies)", t): return "military"
    if re.search(r"formerly utilized|nuclear|uranium", t): return "industry"
    if re.search(r"masonic|odd fellows|grange|clubhouse|elks", t): return "institution"
    if re.search(r"manufacturing", t): return "industry"
    if re.search(r"\bcaves?\b|cavern", t): return "cave"
    if re.search(r"\bcastles?\b", t): return "mansion"
    return "amuse"
for fn in ("ne/w4/raw/wiki.json", "ne/w5/raw/wiki.json"):
    if not os.path.exists(fn): continue
    for r in json.load(open(fn)):
        c_ = r["cat"]; dem = "Defunct" in c_ or "Demolished" in c_
        if not re.search(r"cave|castle|rink|water park|amusement|bowling|ice hockey|sports venue|tunnel|ammunition|arsenal|army installation|formerly utilized|nuclear|uranium|masonic|odd fellows|grange|clubhouse|elks|armor|manufacturing", c_, re.I): continue
        if re.search(r"Tunnels in|Railroad tunnels in", c_) and not re.search(r"abandon|former|disused|defunct", (r.get("d") or "") + r["t"], re.I): continue  # working tunnels are not decay
        if re.search(r"Sports venues|Amusement parks in|ice hockey", c_) and not dem: continue  # operating venues are not decay
        note_or_add({"i": "wp" + re.sub(r"\W", "", r["t"])[:40], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[wcat(c_ + " " + r["t"])],
                     "s": SI["documented"], "cd": CD["Condition not verified"], "lp": 0, "l": ("Historic lodge or club building (use not checked)" if re.search(r"Masonic|Odd Fellows|Grange|Clubhouse|Elks", c_) else "") or re.sub(r" in (the United States|[A-Z][\w .,()]+)$", "", c_).rstrip("s").replace("Defunct ", "Former "),
                     "n": r["t"], "x": {k: v for k, v in {"Wikipedia category": c_, "Description": r.get("d") or None}.items() if v},
                     "src": "https://en.wikipedia.org/wiki/" + r["t"].replace(" ", "_")}, "Wikipedia: " + c_.split(" in ")[0])

# Closed bank branches (FDIC), former civic buildings, lodges and clubs, abandoned tunnels (fetch_civic.py)
CK2 = {"bank": ("business", "Closed bank branch"), "civic": ("civic", "Former civic building"), "lodge": ("institution", "Former lodge or club"), "tunnel": ("transport", "Abandoned tunnel")}
if os.path.exists("raw/civic.json"):
    for r in json.load(open("raw/civic.json")):
        cat, lab = CK2[r["kind"]]; t = r.get("tags") or {}
        if r["kind"] == "civic" and t.get("Former use"): lab = "Former " + t["Former use"].replace("townhall", "town hall")
        if r["kind"] == "tunnel": lab = "Abandoned " + (t.get("Type") or "tunnel")
        st = "abandoned" if r.get("life") == "abandoned" else "disused"
        if r["src"] == "fdic": st = "disused"
        src = "https://banks.data.fdic.gov/bankfind-suite/oscr" if r["src"] == "fdic" else f"https://www.openstreetmap.org/{ {'n':'node','w':'way','r':'relation'}[r['id'][0]] }/{r['id'][1:]}"
        x = {k: v for k, v in t.items() if v}
        if r["src"] == "fdic": x["Note"] = "FDIC records the branch as closed and no bank uses the address today. The building may since have a new non-bank use."
        note_or_add({"i": "cv" + r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[st], "cd": CD["Condition not verified"], "lp": 0,
                     "l": lab, "n": r.get("name") or "", "x": x, "src": src}, "civic: " + r["kind"])

# Closed public schools (NCES) and closed hospitals (CMS) (fetch_closed_facilities.py)
if os.path.exists("raw/facilities.json"):
    for r in json.load(open("raw/facilities.json")):
        t = r.get("tags") or {}
        if r["kind"] == "school": cat, lab = "school", "Closed public " + (t.get("Type") or "school")
        else: cat, lab = "hospital", "Closed " + (t.get("Type") or "hospital") + (f" ({t.get('Medicare certification ended', '')[:4]})" if t.get("Medicare certification ended") else "")
        note_or_add({"i": r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI["disused"], "cd": CD["Condition not verified"], "lp": 0,
                     "l": lab, "n": r.get("name") or "", "x": {**{k: v for k, v in t.items() if v}, "Note": "The building may since have been reused or demolished."}, "src": r["link"]}, "facilities: " + r["kind"])

# Ships, wrecks, railcars, junkyards, drive-ins, airfields, piers, lighthouses, canals, dams, ski lifts, towers (fetch_wrecks.py)
if os.path.exists("raw/wrecks.json"):
    import sys as _s; _s.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import wreck_rules
    for r in json.load(open("raw/wrecks.json")):
        note_or_add(wreck_rules.record(r, CI, SI, CD), "wrecks: " + r["kind"])


# New York liquor licenses surrendered with no active license at the address (fetch_liquor.py)
LQK = {"Cabaret": ("nightlife", "Closed cabaret or nightclub"), "Night Club": ("nightlife", "Closed nightclub"), "Tavern": ("nightlife", "Closed tavern"), "Bottle Club": ("nightlife", "Closed bottle club"),
      "Restaurant": ("nightlife", "Closed bar or tavern"), "Restaurant Brewer": ("nightlife", "Closed brewpub"), "Club": ("institution", "Closed club (liquor license surrendered)"),
      "Summer Club": ("institution", "Closed summer club"), "Catering Establishment": ("business", "Closed catering hall"), "Hotel": ("recreation", "Closed hotel bar or hotel"),
      "Summer Hotel": ("recreation", "Closed summer hotel"), "Summer Hotel Liquor": ("recreation", "Closed summer hotel"), "Golf Club": ("recreation", "Closed golf club"),
      "Golf Venue": ("recreation", "Closed golf venue"), "Legitimate theatre": ("recreation", "Closed theatre"), "Bowling": ("amuse", "Closed bowling alley")}
if os.path.exists("raw/liquor/ny_closed.json") and "nightlife" in CI:
    for r in json.load(open("raw/liquor/ny_closed.json"))["rows"]:
        cat, lab = next((v for k_, v in LQK.items() if r["type"].startswith(k_)), ("nightlife", "Closed bar or club"))
        note_or_add({"i": "nysla" + re.sub(r"\W", "", r["id"]), "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI["disused"], "cd": CD["Condition not verified"], "lp": 0,
             "l": lab, "n": r["name"] or r["addr"], "x": {"License": f"New York {r['type']} license" + (f" first issued {r['first']}" if r["first"] else "") + f", surrendered (listed inactive; expiry date {r['expired']})",
             "Address": f"{r['addr']}, {r['city']}", "Note": "No license is active at this address now. A surrendered license means the licensee gave it up; the building may hold a business under a new name."},
             "src": "https://data.ny.gov/d/6dg3-2z7i"}, "NY liquor licenses")
# WARN notices: only where a notice usually means the whole site closes
WHOLE = re.compile(r"hotel|motel|inn|resort|restaurant|diner|store|supermarket|grocery|department|mall|retail|shop|hospital|nursing|rehab|care|school|college|theat|cinema|bank|club|casino|plant|factory|warehouse|distribution", re.I)
if os.path.exists("raw/warn/nj_warn.json"):
    for r in json.load(open("raw/warn/nj_warn.json")):
        if not WHOLE.search((r.get("cat") or "") + " " + r["company"]): continue
        note_or_add({"i": f"warn{round(r['lat']*1e5)}_{round(r['lon']*1e5)}", "a": round(r["lat"], 5), "o": round(r["lon"], 5),
                     "c": CI["closedbiz"], "s": SI["disused"], "cd": CD["Condition not verified"], "lp": 0, "l": "Closing or mass layoff notice (NJ WARN)",
                     "n": r["place"], "x": {"Notice": f"{r['company']}, {r['city']}: {r['workers']} workers, effective {r['effective']} (posted {r['posted']})",
                                           "Note": "A WARN notice covers closings and mass layoffs of 50 or more workers; check whether the whole site closed."},
                     "src": "https://www.nj.gov/labor/lwdhome/warn/"}, "WARN notices")
# News reports (tools/news_scan.py): sentences that pair a street address with a status word
NK = {"demolished": ("documented", "Demolished", "Demolished (news report)"), "slated": ("documented", "Slated for demolition", "Slated for demolition (news report)"),
      "seized": ("documented", "Seized or forfeited", "Seized or forfeited property (news report)"), "sheriff": ("documented", "Condition not verified", "Sheriff or tax sale reported (news report)"),
      "condemned": ("vacant", "Condition not verified", "Condemned building (news report)"), "closing": ("disused", "Condition not verified", "Closed or closing (news report)"),
      "vacant": ("vacant", "Condition not verified", "Vacant building (news report)"), "redevelopment": ("documented", "Condition not verified", "Area in need of redevelopment (news report)")}
def ncat(t):
    t = t.lower()
    for k, rx in (("campus", r"office|corporate|headquarters|campus"), ("business", r"hotel|motel|restaurant|diner|store|mall|shopping|bank"), ("hospital", r"hospital|nursing"),
                  ("school", r"school|college"), ("church", r"church|synagogue|parish"), ("industry", r"factory|plant|mill|warehouse|industrial"), ("recreation", r"golf|country club|theater|theatre|cinema")):
        if re.search(rx, t): return k
    return "building"
for NEWS, TAG in (("raw/news/news_hits.json", "news reports"), ("raw/search/sweep_hits.json", "search sweep"), ("raw/crawl/crawl_hits.json", "link crawl")):
    if not os.path.exists(NEWS): continue
    for r in json.load(open(NEWS))["hits"]:
        st, cd, lab = NK[r["kind"]]; top = r["reports"][0]
        note_or_add({"i": f"news{round(r['lat']*1e5)}_{round(r['lon']*1e5)}", "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[ncat(" ".join(x["title"] for x in r["reports"]))],
                     "s": SI[st], "cd": CD[cd], "lp": 0, "l": lab, "n": r.get("name") or r["addr"].title().replace(", Nj,", ", NJ").split(",")[0],
                     "x": {"News": "; ".join(f"{x['title']} ({x['site']}, {x['date']})" for x in r["reports"][:3]),
                           "Note": ("Coordinates written on an explorer or history page found by the link crawl. Read the page before relying on it." if r.get("coords") else "Found by matching an address and a status word in the same sentence of a news report. Read the report before relying on it.")},
                     "src": top["link"]}, TAG)
CK = next((p for p in ("../atlas/inputs/checked_places.json", "atlas/inputs/checked_places.json") if os.path.exists(p)), None)
CURATED = json.load(open(CK))["places"] if CK else []
tree = cKDTree([xy(x["a"], x["o"]) for x in S])  # again, so places added above (schools, news, wrecks) can be matched too
cur_ids = set()
for c in CURATED:
    cid = "cur" + re.sub(r"\W", "", c["n"])[:24]
    while cid in cur_ids: cid += "2"  # two entries whose names start alike
    cur_ids.add(cid)
    rec = {"i": cid, "a": c["a"], "o": c["o"], "c": CI[c["c"]], "s": SI[c["s"]], "cd": CD[c["cd"]], "lp": 0, "l": c["l"], "n": c["n"],
           "x": c["x"], "src": c["src"], "cur": 1}
    q = xy(rec["a"], rec["o"]); near = [j for j in tree.query_ball_point(q, 0.08) if re.sub(r"\W", "", S[j].get("n", "").lower())[:8] == re.sub(r"\W", "", c["n"].lower())[:8]]
    if near: S[near[0]].update({k: v for k, v in rec.items() if k not in ("i", "a", "o")}); n["curated (updated)"] += 1
    else:
        k = county(rec["a"], rec["o"])
        if k is not None: rec["k"] = k; S.append(rec); n["curated"] += 1
print("status:", dict(n))
json.dump(d, open("site/data/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
