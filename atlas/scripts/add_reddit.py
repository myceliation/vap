"""Link Reddit posts (raw/reddit/reddit_posts.csv from reddit_archive.py) to places on the map, using the title and,
when reddit_archive.py --context has run, the post text and comments (raw/reddit/reddit_context.jsonl, kept local).

Clues read from each post: place names, town and city names (Census county subdivisions and places in the US part of
the map; cities in Quebec and the Maritimes), county names, state names and abbreviations, the post flair (urbexnewengland
flairs posts by state), the subreddit's own area, and building-type words (school, mill, hospital, theater ...).

Passes, strongest first:
  1 full name: the text contains a place's full name (with a distinctive word); unique in the subreddit's area,
    or narrowed to one place by a town, county or state in the text.
  2 partial name: every distinctive word of a place's name plus its building type (for example "Adams Theater"),
    with the place inside the town or area the post names.
  3 town and type: the post names a town and a building type, and exactly one place of that type is in that town.
  4 new town-level report: the post names a town (unambiguous in its area) and a building type, and nothing on the
    map matches; a new place is added at the town's center, marked "Approximate (town or area)".
Usage: python add_reddit.py site/data/sites.json ne/ny/site/data/sites.json ... (all files at once)"""
import csv, io, json, os, re, sys, zipfile
from collections import defaultdict
P = "raw/reddit/reddit_posts.csv"; CTX = "raw/reddit/reddit_context.jsonl"
GENERIC = {"school", "church", "hospital", "mill", "farm", "house", "station", "park", "cemetery", "bridge", "building", "store", "camp", "the", "old",
           "abandoned", "former", "new", "north", "south", "east", "west", "road", "street", "lake", "pond", "creek", "river", "mine", "quarry", "site", "bank",
           "county", "township", "city", "town", "village", "borough", "center", "centre", "hall", "memorial", "saint", "mount", "fort", "point", "plant"}
STATES = {"NJ": ["new jersey", "nj", "jersey"], "NY": ["new york", "ny", "nyc", "upstate"], "PA": ["pennsylvania", "pa", "penn"], "DE": ["delaware"],
          "MD": ["maryland", "md"], "DC": ["dc", "d c", "washington dc"], "CT": ["connecticut", "ct", "conn"], "RI": ["rhode island", "ri"],
          "MA": ["massachusetts", "mass", "ma"], "VT": ["vermont", "vt"], "NH": ["new hampshire", "nh"], "ME": ["maine"],
          "QC": ["quebec", "québec", "qc"], "NB": ["new brunswick", "nb"], "NS": ["nova scotia", "ns"], "PE": ["prince edward island", "pei"]}
AREA = {}
for subs, sts in (("urbexnj abandonednj njurbex newjersey", "NJ"), ("urbexnyc abandonednyc urbexny upstate_urbex", "NY NJ"),
                  ("urbexpa abandonedpennsylvania", "PA"), ("phillyurbex", "PA NJ DE"), ("pittsburghurbex", "PA"), ("urbexmaryland baltimoreurbex", "MD DC DE"),
                  ("urbexnewengland newenglandurbex abandonednewengland", "CT RI MA VT NH ME"), ("urbexct", "CT"), ("massurbex", "MA"), ("urbexmaine", "ME"),
                  ("urbexvermont", "VT"), ("urbexnh", "NH"), ("urbexquebec urbexmtl abandonedmontreal", "QC"), ("abandonedcanada", "QC NB NS PE")):
    for x in subs.split(): AREA[x] = set(sts.split())
# building-type words -> map category
TYPES = [("school", r"school|academy|schoolhouse"), ("college", r"college|university|campus|seminary"), ("hospital", r"hospital|sanatorium|sanitarium|asylum|infirmary"),
         ("institution", r"state school|training school|developmental center|orphanage|poor ?farm|almshouse|lodge|grange|masonic"),
         ("church", r"church|chapel|synagogue|temple|cathedral|convent|monastery"), ("mill", r"\bmills?\b|textile|woolen"),
         ("industry", r"factory|plant|works|foundry|brewery|distillery|cannery|warehouse|refinery|kiln"), ("power", r"power ?plant|power station|generating station|substation|dam\b"),
         ("rail", r"railroad|railway|\btrain\b|train station|\bdepot\b|tunnel|trestle|rail ?yard|subway station|interlocking"), ("military", r"\bfort\b|bunker|battery|nike|missile|army|navy|military|armory|barracks|radar"),
         ("business", r"motel|hotel|inn\b|diner|restaurant|bar\b|store|mall|bank|gas station|shop"), ("amuse", r"amusement|theme park|rink|bowling|arcade|water ?park|zoo|drive-?in"),
         ("theater", r"theater|theatre|cinema|movie"), ("mansion", r"mansion|estate|castle|manor"), ("house", r"\bhouse\b|home|farmhouse|cabin|cottage|bungalow"),
         ("farm", r"\bfarm|barn|silo|dairy"), ("recreation", r"\bcamp\b|resort|golf|country club|ski|pool|bath ?house"), ("cemetery", r"cemetery|graveyard|burial|tomb"),
         ("mine", r"\bmines?\b|quarry|colliery|shaft|adit"), ("civic", r"prison|jail|penitentiary|reformatory|police|fire ?house|town hall|courthouse|post office|library"),
         ("bridge", r"bridge|viaduct|aqueduct"), ("ghost", r"ghost town|abandoned town|abandoned village|lost town")]
TYPE_TO_CAT = {"theater": "amuse", "bridge": "transport", "ghost": "lost", "rail": "transport", "college": "school", "mill": "industry", "ski": "ski"}
TYPE_CATS = {"business": {"business", "closedbiz"}, "recreation": {"recreation", "camp", "youth", "ski"}, "college": {"school", "campus"}, "industry": {"industry", "brownfield"},
             "mill": {"industry"}, "house": {"house", "building"}, "ghost": {"lost"}, "rail": {"transport"}, "bridge": {"transport"}, "theater": {"amuse", "business", "closedbiz"}}
def cat_ok(site, typ): return catkeys[site["c"]] in TYPE_CATS.get(typ, {TYPE_TO_CAT.get(typ, typ)})
TYPE_LABEL = {"amuse": "amusement place or rink", "recreation": "camp or resort", "business": "business", "industry": "factory or industrial site",
              "power": "power plant", "rail": "railroad site", "military": "military site", "civic": "civic building", "institution": "institution",
              "mansion": "mansion or estate", "ghost": "ghost town", "mine": "mine or quarry"}
STATE_PHRASES = r"\b(west new york|new york city|new york|new jersey|new hampshire|new brunswick|new england|rhode island|nova scotia|prince edward island|north jersey|south jersey|central jersey)\b"


def norm(s): return re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower().replace("&", " and ").replace("'", "")).split()


def ttype(text):
    found = [k for k, rx in TYPES if re.search(rx, text, re.I)]
    if not found: return None
    if "ghost" in found: return "ghost"
    return found[0]


files = sys.argv[1:]
data = [json.load(open(f)) for f in files]
for d in data:  # start clean, so the script can run again after more posts are collected
    d["sites"] = [x for x in d["sites"] if not str(x.get("i", "")).startswith("rd")]
    for x in d["sites"]:
        if x.get("x") and "Reddit posts" in x["x"]: del x["x"]["Reddit posts"]
catkeys = [k for k, _ in data[0]["meta"]["cats"]]; CI = {k: i for i, k in enumerate(catkeys)}
df = defaultdict(int)
for d in data:
    for s in d["sites"]:
        for w in set(norm(s.get("n"))): df[w] += 1
def distinct(t): return [w for w in t if df[w] <= 30 and len(w) >= 4 and w not in GENERIC]

# ---- towns: US county subdivisions (Census) with polygons, so posts can be placed and places can be checked against them
from shapely.geometry import shape, Point
from shapely.strtree import STRtree
import shapefile
TOWNS = defaultdict(list); tpolys, tinfo = [], []
FIPS = {"34": "NJ", "36": "NY", "42": "PA", "10": "DE", "24": "MD", "11": "DC", "09": "CT", "44": "RI", "25": "MA", "50": "VT", "33": "NH", "23": "ME"}
for fp, st in FIPS.items():
    z = f"raw/cousub/cb_2023_{fp}_cousub_500k.zip"
    if not os.path.exists(z): continue
    zz = zipfile.ZipFile(z); b = f"cb_2023_{fp}_cousub_500k"
    r = shapefile.Reader(shp=io.BytesIO(zz.read(b + ".shp")), dbf=io.BytesIO(zz.read(b + ".dbf")))
    f = [x[0] for x in r.fields[1:]]; ni = f.index("NAME"); ci = f.index("NAMELSADCO") if "NAMELSADCO" in f else None
    for sr in r.iterShapeRecords():
        try: g = shape(sr.shape.__geo_interface__).buffer(0)
        except Exception: continue
        name = sr.record[ni]
        if not name or name.lower().startswith("county subdivisions not defined"): continue
        key = " ".join(norm(name))
        if len(key) < 4 or key in GENERIC: continue
        TOWNS[key].append(len(tinfo)); tinfo.append((name, st, (sr.record[ci] if ci is not None else "").lower(), g)); tpolys.append(g)
# Canadian cities (rough: Natural Earth populated places are not loaded here; use the region's own place names instead)
for key, cities in {"montreal": ("Montreal", "QC", 45.5019, -73.5674), "quebec city": ("Quebec City", "QC", 46.8131, -71.2075), "halifax": ("Halifax", "NS", 44.6488, -63.5752),
                    "moncton": ("Moncton", "NB", 46.0878, -64.7782), "saint john": ("Saint John", "NB", 45.2733, -66.0633), "fredericton": ("Fredericton", "NB", 45.9636, -66.6431),
                    "charlottetown": ("Charlottetown", "PE", 46.2382, -63.1311), "sherbrooke": ("Sherbrooke", "QC", 45.4042, -71.8929), "gatineau": ("Gatineau", "QC", 45.4765, -75.7013),
                    "trois rivieres": ("Trois-Rivieres", "QC", 46.343, -72.5477), "sydney": ("Sydney", "NS", 46.1368, -60.1942)}.items():
    TOWNS[key].append(len(tinfo)); tinfo.append((cities[0], cities[1], "", Point(cities[3], cities[2]).buffer(0.08))); tpolys.append(tinfo[-1][3])
COMMON_WORD_TOWNS = {"union", "washington", "franklin", "lincoln", "clinton", "salem", "bristol", "jackson", "madison", "hope", "liberty", "unity", "harmony",
                     "independence", "chester", "greene", "warren", "dover", "berlin", "milford", "orange", "summit", "fairfield", "middletown", "springfield",
                     "newport", "portland", "concord", "manchester", "lebanon", "canton", "eagle", "mansfield", "hanover", "wayne", "monroe", "marion",
                     "jefferson", "hamilton", "carroll", "lewis", "grant", "plymouth", "chatham", "essex", "sussex", "kent", "york", "princeton", "victory",
                     "paradise", "west", "east", "north", "south", "center", "central", "mount", "rock", "highland", "lake", "river", "valley", "mountain"}

idx = defaultdict(list); byt = defaultdict(list)
tree = STRtree(tpolys) if tpolys else None
for fi, d in enumerate(data):
    cs = d["meta"]["counties"]
    for si, s in enumerate(d["sites"]):
        n = s.get("n") or ""; c = cs[s["k"]] if s.get("k") is not None and s["k"] < len(cs) else {}
        info = (fi, si, (c.get("n") or "").lower(), c.get("st") or "")
        if tree is not None:  # which town the place is in
            p = Point(s["o"], s["a"]); tid = None
            for i in tree.query(p):
                if tpolys[i].contains(p): tid = i; break
            if tid is not None: byt[tid].append(info)
        if n.startswith("Near ") or re.match(r"^\d", n) or re.search(r" (County|Township|Borough)$", n): continue
        t = norm(n)
        if len(t) < 2 or len(" ".join(t)) < 8 or not distinct(t): continue
        idx[" ".join(t)].append(info)
for k in list(idx):
    if k in TOWNS: del idx[k]  # a place named only after its town ("Lake Placid") says nothing about which place a post means
pidx = defaultdict(list)  # distinctive-word set -> places (for partial names)
for k, v in idx.items():
    dk = tuple(sorted(set(distinct(k.split()))))
    if dk: pidx[dk] += v

posts = list(csv.DictReader(open(P, encoding="utf-8")))
ctx = {}
if os.path.exists(CTX):
    for line in open(CTX, encoding="utf-8"):
        try: j = json.loads(line); ctx[j["id"]] = j.get("text", "")
        except Exception: pass
hits = defaultdict(list); new = []; stats = defaultdict(int)


def states_in(text, flair, sub):
    out = set(); low = " " + " ".join(norm(text + " " + flair)) + " "
    for st, words in STATES.items():
        if any(f" {w} " in low for w in words if len(w) > 2) or re.search(r"\b" + st + r"\b", text + " " + flair): out.add(st)
    return out


for p in posts:
    text = p["title"] + " " + ctx.get(p["id"], "")
    words = norm(text); tl = " " + " ".join(words) + " "
    area = AREA.get(p["subreddit"].lower()); sts = states_in(text, p.get("flair", ""), p["subreddit"])
    scope = (sts & area) if (area and sts & area) else (sts or area or set())
    def in_scope(c): return not scope or c[3] in scope
    def named(c):
        cn = c[2].replace(" county", "")
        return bool(cn and f" {cn} " in tl and f" {cn} county " in tl) or bool(cn and f" {cn} " in tl and c[3] in sts)
    # towns named in the text (state names removed first, so "New York" is not read as the town of York)
    twords = norm(re.sub(STATE_PHRASES, " ", text, flags=re.I))
    towns = []
    for n in (4, 3, 2, 1):
        for i in range(len(twords) - n + 1):
            k = " ".join(twords[i:i + n])
            if n == 1 and k in TOWNS and not re.search(r"(\b(in|at|near|of|outside|around)\s+|^)" + re.escape(k.title()) + r"\b|\b" + re.escape(k.title()) + r"\s*(,|\b(NJ|NY|PA|MD|DE|CT|RI|MA|VT|NH|ME|township|twp|county)\b)", text):
                continue
            for tid in TOWNS.get(k, []):
                name, st, county, g = tinfo[tid]
                if scope and st not in scope: continue
                if k in COMMON_WORD_TOWNS and st not in sts: continue
                towns.append(tid)
    towns = list(dict.fromkeys(towns))
    if len({tinfo[t][1] + tinfo[t][0] for t in towns}) > 1:  # several towns of that name in scope: keep only if a state narrows it
        towns = [t for t in towns if tinfo[t][1] in sts] if sts else []
    towns = [t for t in towns if tinfo[t][0].strip()]
    town_places = {(c[0], c[1]) for t in towns for c in byt.get(t, [])}
    ttext = text
    for t in towns: ttext = re.sub(re.escape(tinfo[t][0].split(" town")[0].split(" city")[0].split(" township")[0]), " ", ttext, flags=re.I)
    typ = ttype(ttext)
    done = False
    # 1 full names
    for n in range(min(8, len(words)), 1, -1):
        for i in range(len(words) - n + 1):
            k = " ".join(words[i:i + n])
            if k not in idx: continue
            cands = [c for c in idx[k] if in_scope(c)]
            if len(cands) > 1: cands = [c for c in cands if (c[0], c[1]) in town_places or named(c)]
            nd = len(distinct(k.split()))
            if len(cands) == 1 and (nd >= 2 or (cands[0][0], cands[0][1]) in town_places or named(cands[0]) or (area and len(area) <= 2)):
                hits[cands[0][:2]].append(p); stats["full name"] += 1; done = True; break
        if done: break
    # 2 partial names
    if not done and typ:
        dw = set(distinct(words))
        for dk, cands in pidx.items():
            if not set(dk) <= dw: continue
            cands = [c for c in cands if in_scope(c) and (len(dk) >= 2 or (c[0], c[1]) in town_places)]
            cands = [c for c in cands if cat_ok(data[c[0]]["sites"][c[1]], typ)]
            if len({c[:2] for c in cands}) == 1:
                hits[cands[0][:2]].append(p); stats["partial name"] += 1; done = True; break
    # 3 town and type
    if not done and typ and len(towns) == 1:
        tt = [c for c in byt.get(towns[0], []) if cat_ok(data[c[0]]["sites"][c[1]], typ)]
        if len(tt) == 1:
            hits[tt[0][:2]].append(p); stats["town and type"] += 1; done = True
    # 4 new town-level report
    if not done and len(towns) == 1 and typ:
        name, st, county, g = tinfo[towns[0]]; c = g.representative_point()
        name = re.sub(r" (town|city|township|borough|village|plantation|gore|grant|location|unorganized territory)$", "", name)
        new.append((p, name, st, c.y, c.x, typ, county)); stats["new town-level report"] += 1
    if not done and (len(towns) != 1 or not typ): stats["no usable clue"] += 1

# What posts and comments say about a place's state, dated by the post ("as of"). Descriptive only; the same words
# a visitor can tag on the map. Negated or hypothetical mentions are not read separately, so the label says "mentioned".
STATE_WORDS = [("demolished", r"\b(demolished|torn down|tore (it|them) down|razed|bulldoz|knocked down|gone now|no longer there)"),
               ("demolition under way", r"\b(being demolished|demolition (has )?start|demo crew|tearing (it )?down)"),
               ("burned", r"\b(burn(ed|t) down|fire gutted|arson|went up in flames)"),
               ("reopened or reused", r"\b(reopened|renovat|being restored|turned into|converted (in)?to|new owners? (are|is) fixing)"),
               ("fenced", r"\bfenc(e|ed|ing)\b"), ("boarded up", r"\bboarded( up)?\b"), ("cameras", r"\b(cameras?|camera system|motion sensor)"),
               ("security or patrols", r"\b(security guard|security (car|patrol|company)|guard (dog|shack)|patrolled|caretaker)"),
               ("police contact reported", r"\b(cops|police|state troopers?)\b"), ("posted no trespassing", r"\b(no trespassing|posted)\b"),
               ("people living there", r"\b(squatters?|homeless|someone (is )?living|people living)"), ("dogs", r"\b(dogs|pit ?bull)\b"),
               ("unsafe structure", r"\b(floor (gave|collapsed)|roof (caved|collapsed|is gone)|unsafe|structurally)"),
               ("flooded", r"\b(flooded|under water|standing water)"), ("asbestos", r"\basbestos\b"),
               ("graffiti", r"\bgraffiti|tagged up\b"), ("scrapped", r"\b(scrappers?|stripped|copper (is )?gone|copper thieves)")]
STATE_RX = [(k, re.compile(rx, re.I)) for k, rx in STATE_WORDS]
def state_of(posts):
    found, newest = [], ""
    for q in posts:
        t = (q.get("title", "") + " " + ctx.get(q["id"], ""))
        for k, rx in STATE_RX:
            if k not in found and rx.search(t): found.append(k); newest = max(newest, q["created"])
    return found, newest

for (fi, si), ps in hits.items():
    s = data[fi]["sites"][si]; ps = sorted({q["id"]: q for q in ps}.values(), key=lambda q: q["created"], reverse=True)
    sw, asof = state_of(ps)
    if sw: s.setdefault("x", {})["Reddit: state mentioned"] = f"As of {asof[:7]}: " + ", ".join(sw) + " (words used in the post or its comments; check before relying on it)"
    s.setdefault("x", {})["Reddit posts"] = "; ".join(f"{q['title'][:120]} (r/{q['subreddit']}, {q['created']}) {q['permalink']}" for q in ps[:3]) + \
                                             (f"; and {len(ps) - 3} more" if len(ps) > 3 else "")
# new places go to the file whose counties cover the point (first file whose county list has the state)
groups = defaultdict(list)
for p, town, st, lat, lon, typ, county in new: groups[(town, st, typ, county)].append((p, lat, lon))
added = 0
for (town, st, typ, county), ps in groups.items():
    lat, lon = ps[0][1], ps[0][2]
    for fi, d in enumerate(data):
        cs = d["meta"]["counties"]
        ks = [i for i, c in enumerate(cs) if c.get("st") == st]
        if not ks: continue
        # nearest county record by stored centre, if the file has one; else the first county of that state
        ks2 = [i for i in ks if cs[i]["n"].lower().replace(" county", "") == county.replace(" county", "")]
        if not ks2: continue  # that county is in another file
        k = ks2[0]
        meta = d["meta"]; cat = TYPE_TO_CAT.get(typ, typ) if typ else "building"
        if cat not in CI: cat = "building"
        ps = sorted(ps, key=lambda q: q[0]["created"], reverse=True)
        d["sites"].append({"i": f"rd{st}{re.sub(r'\\W', '', town)[:20]}{typ or 'x'}", "a": round(lat, 5), "o": round(lon, 5), "c": CI[cat],
                           "s": meta["states"].index("documented"), "cd": meta["cond"].index("Condition not verified"), "lp": 1, "k": k,
                           "l": f"Reported on Reddit: abandoned {TYPE_LABEL.get(typ, typ)} in {town}", "n": ps[0][0]["title"][:90],
                           "x": {"Reddit posts": "; ".join(f"{q[0]['title'][:120]} (r/{q[0]['subreddit']}, {q[0]['created']}) {q[0]['permalink']}" for q in ps[:5]) +
                                 (f"; and {len(ps) - 5} more" if len(ps) > 5 else ""),
                                 "Location": f"Only the town is known ({town}, {st}). The pin is at the town's center, not at the place."},
                           "src": ps[0][0]["permalink"]})
        added += 1; break
for f, d in zip(files, data):
    json.dump(d, open(f, "w"), separators=(",", ":"), ensure_ascii=False)
print(f"{len(posts)} posts ({len(ctx)} with post text and comments): {dict(stats)}; {len(hits)} places linked, {added} town-level reports added")
