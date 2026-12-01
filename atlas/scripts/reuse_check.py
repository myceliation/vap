#!/usr/bin/env python3
"""Is the place still what the map says?  Cross-checks every mapped place against what is there now.

  python scripts/reuse_check.py site/data/sites.json ne/*/site/data/sites.json      (before rate.py; needs Overture files)

1. Same name still open: an open Overture Maps listing with the same name within 150 m (300 m for camps, parks,
   ski areas and other large grounds). The place may never have closed, or may have reopened.
2. Reused: an open listing of a building-type business (store, restaurant, school, church, clinic, hotel, factory and
   so on) within 35 m (70 m for schools, hospitals, factories, campuses and other big sites). Home-based service
   listings (contractors, realtors, lawyers, consultants), ATMs, parks and landmarks are ignored, because they are
   often filed at a house or a town centre rather than at a building.
3. No building: for building-type places, no building outline (Overture buildings, which merge OpenStreetMap,
   Microsoft and Google outlines) within 30 m. The building may have been demolished, or the point may be off.
Findings go on the card ("Now at this spot", "Building check"). For places whose condition was not checked by a person
("As mapped in OpenStreetMap" or "Condition not verified"), the condition changes to one of the new conditions, so they
can be filtered on the map. Hand-checked conditions are never changed.
"""
import json, math, os, re, sys
import duckdb
from scipy.spatial import cKDTree
K = math.cos(math.radians(41.5)); xy = lambda a, o: (o * 111320 * K, a * 110570)          # metres
NEWC = ["Open business listed at this spot (possibly reused)", "Same name listed as open (possibly still operating)", "No building outline at this spot (possibly demolished)"]
KEEP = re.compile(r"store|shop|restaurant|eatery|cafe|coffee|bakery|bar$|pub|brewery|winery|distillery|school|college|university|academy|preschool|day_?care|child_care|"
                  r"place_of_worship|church|mosque|synagogue|temple|hospital|clinic|dental|medical_center|urgent_care|nursing|senior_living|assisted|rehab|hotel|motel|inn$|resort|"
                  r"bed_and_breakfast|bank|credit_union|gym|fitness|sport|manufactur|factory|warehouse|distribution|supermarket|grocery|pharmacy|gas_station|fuel|car_dealer|auto_repair|"
                  r"automotive_repair|car_wash|library|museum|theat|cinema|bowling|arena|stadium|post_office|fire_station|police|town_hall|government|community_center|event_venue|"
                  r"banquet|wedding|funeral|camp|marina|golf|ski|amusement|water_park|zoo|farm|garden_center|nightclub|lounge|food|pizza|deli|diner|liquor|hardware|furniture|"
                  r"veterinar|kennel|storage|office_building|coworking|laundromat|salon|barber|spa$|tattoo|bowling|skating|ice_rink|swimming|recreation", re.I)
DROP = re.compile(r"home_service|real_estate|professional|attorney|legal|lawyer|consult|financial_service|insurance|media|design_service|technical_service|building_or_construction|"
                  r"contractor|event_or_party_service|atm|historic_site|landmark|park$|national_park|state_park|structure_and_geography|public_and_government_association|"
                  r"political|non_profit|organization|^$", re.I)
JUNK = re.compile(r"\b(atm|redbox|little free library|amazon (locker|hub)|bus stop|parking|ev charg|charging station|coinstar|bitcoin|western union|moneygram|ups drop|fedex drop|usps (box|collection))\b", re.I)
BIG = {"school", "hospital", "industry", "campus", "institution", "military", "power", "amuse", "recreation", "youth", "camp", "ski", "preserve", "farm", "collection"}
BIGUSE = re.compile(r"school|college|university|academy|hospital|medical_center|nursing|senior|manufactur|factory|warehouse|distribution|storage|stadium|arena|event_venue|"
                    r"banquet|place_of_worship|church|hotel|resort|golf|sport|gym|fitness|supermarket|shopping_center|mall|camp|marina|ski|amusement|zoo|farm|museum|library", re.I)
OUTDOOR = {"camp", "ski", "preserve", "amuse", "recreation", "farm", "youth", "garden", "orchard"}
CHECK = {"business", "closedbiz", "building", "nightlife", "school", "hospital", "church", "institution", "industry", "civic", "mansion", "collection", "campus",
         "power", "amuse", "recreation", "youth", "camp", "ski", "military", "farm"}   # contaminated sites, landfills, dams, cemeteries and the like can be in use and still belong on the map
BUILDING = {"list", "building", "institution", "industry", "hospital", "school", "church", "civic", "mansion", "house", "closedbiz", "business", "nightlife", "collection", "power"}
STOP = {"the", "and", "of", "at", "inc", "llc", "co", "company", "corp", "former", "old", "closed", "abandoned", "near", "center", "centre", "st", "saint", "nj", "ny", "pa", "school",
        "church", "hotel", "restaurant", "building", "house", "avenue", "ave", "road", "street", "north", "south", "east", "west", "lake", "park", "site", "station",
        "county", "township", "twp", "borough", "city", "new", "jersey", "york", "main", "route", "highway", "store", "shop", "inn", "club", "camp", "farm", "bar", "lounge", "grill", "cafe", "pizza", "pizzeria", "deli", "tavern",
        "pub", "sushi", "kitchen", "bakery", "salon", "market", "food", "foods", "service", "services", "auto", "studio", "hall", "historic", "historical", "society",
        "museum", "chinese", "italian", "mexican", "american", "family", "bank", "express", "plus", "group", "shoppe", "boutique", "llp", "pllc", "associates"}
toks = lambda s: {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(t) > 2 and t not in STOP}
def first(s):
    for t in re.findall(r"[a-z0-9]+", re.split(r",| - | branch\b", (s or "").lower())[0]):
        if len(t) > 2 and t not in STOP: return t
FAM = {"nightlife": r"bar|lounge|pub|restaurant|eatery|club|brew|tavern|music|wine|beer",
       "school": r"school|college|academy|learning|education|university|preschool", "church": r"worship|church|chapel|religious|mission",
       "hospital": r"hospital|medical|health|clinic|care|nursing", "building": r"historic|museum|landmark|tour|event|venue|inn|hotel|bed_and|restaurant",
       "mansion": r"historic|museum|landmark|tour|event|venue|inn|hotel|bed_and|wedding", "collection": r"museum|library|gallery|archive|historic|art",
       "business": r"store|shop|restaurant|eatery|cafe|bakery|bank|salon|food|market|bar|pharmacy|gym|dealer|repair|bowling|theat|cinema",
       "closedbiz": r"store|shop|restaurant|eatery|cafe|bakery|bank|salon|food|market|bar|pharmacy|gym|dealer|repair|bowling|theat|cinema",
       "camp": r"camp|recreation|park|sport|retreat|youth|scout", "youth": r"camp|recreation|park|sport|retreat|youth|scout",
       "amuse": r"amusement|park|sport|recreation|golf|pool|bowling|rink|arcade|water", "recreation": r"park|sport|recreation|golf|pool|bowling|rink|hotel|resort|club|bar|restaurant",
       "ski": r"ski|resort|recreation|mountain"}
def same(a, b, cat=None, lc=""):
    a = re.split(r",| - | branch\b", a, flags=re.I)[0]                 # "Bank of X, Town Branch" -> "Bank of X"
    ta, tb = toks(a), toks(b)
    if first(a) not in tb: return False
    if not ta or not tb: return False
    common = ta & tb
    if len(common) >= 2: return 2
    if not ((ta <= tb or tb <= ta) and any(len(t) >= 5 for t in common)): return False
    return 1 if (cat not in FAM or re.search(FAM[cat], lc or "", re.I)) else 0      # one shared word: the listing must be the same kind of place, close by
con = duckdb.connect()
def listings(path, core):
    q = (f"SELECT name, cat, lat, lon FROM '{path}' WHERE status='open' AND name IS NOT NULL AND coalesce(confidence,1) >= 0.6" if core else
         f"SELECT name, cat, lat, lon FROM '{path}' WHERE st='open' AND name IS NOT NULL")
    return [r for r in con.execute(q).fetchall() if not JUNK.search(r[0] or "")]
B = None
if os.path.exists("raw/overture/near_buildings.parquet"):
    bb = con.execute("SELECT x0, y0, x1, y1 FROM 'raw/overture/near_buildings.parquet'").fetchall()
    B = (cKDTree([xy((y0 + y1) / 2, (x0 + x1) / 2) for x0, y0, x1, y1 in bb]), bb)
    print("building outlines:", len(bb))
def near_building(a, o):
    tree, bb = B; px, py = xy(a, o)
    for j in tree.query_ball_point((px, py), 400):               # candidates by centre, then test the box edge distance
        x0, y0, x1, y1 = bb[j]; (ax, ay), (bx, by) = xy(y0, x0), xy(y1, x1)
        dx = max(ax - px, 0, px - bx); dy = max(ay - py, 0, py - by)
        if dx * dx + dy * dy <= 30 * 30: return True
    return False
cache = {}
for p in sys.argv[1:]:
    core = p.startswith("site/"); src = "raw/overture/all.parquet" if core else "ne/raw/places_all.parquet"
    if src not in cache:
        L = listings(src, core); cache[src] = (L, cKDTree([xy(a, o) for _, _, a, o in L])); print(src, "open listings:", len(L))
    L, T = cache[src]
    d = json.load(open(p)); m = d["meta"]; S = d["sites"]
    for c in NEWC:
        if c not in m["cond"]: m["cond"].append(c)
    CI = [c[0] for c in m["cats"]]; CD = {c: i for i, c in enumerate(m["cond"])}
    soft = {CD["As mapped in OpenStreetMap"], CD["Condition not verified"]}; skip = {CD["Active: operating, reopened or reused"], CD["Demolished"]}
    n = {"same": 0, "reuse": 0, "nobld": 0}
    for s in S:
        x = s.setdefault("x", {}); x.pop("Now at this spot", None); x.pop("Building check", None)
        if s.get("cd", 0) in skip or s["i"].startswith(("gnis", "mindat", "nbi")): continue
        cat = CI[s["c"]]; pt = xy(s["a"], s["o"]); hit = None
        nm0 = s.get("n") or ""
        named = nm0 and not nm0.startswith("Near ") and not re.match(r"^\d", nm0)
        for j in (() if cat not in CHECK or not named else  T.query_ball_point(pt, 300 if cat in OUTDOOR else 150)):
            nm, lc, a, o = L[j]
            k = same(nm0, nm, cat, lc)
            if k:
                dist = math.dist(pt, xy(a, o))
                if k == 1 and dist > 60: continue
                hit = ("same", nm, lc, dist); break
        if not hit and cat in CHECK and cat not in OUTDOOR:
            best = None
            for j in T.query_ball_point(pt, 70 if cat in BIG else 35):
                nm, lc, a, o = L[j]
                if not lc or DROP.search(lc) or not KEEP.search(lc): continue
                if cat in BIG and not BIGUSE.search(lc): continue                      # a bank or shop next to a plant or campus is not a reuse of it
                if nm0.startswith("Near ") and toks(nm0[5:]) and toks(nm0[5:]) == toks(nm): continue   # the neighbour the place was named after
                dist = math.dist(pt, xy(a, o))
                if best is None or dist < best[3]: best = ("reuse", nm, lc, dist)
            hit = best
        if hit:
            kind, nm, lc, dist = hit; what = (lc or "business").replace("_", " ")
            x["Now at this spot"] = (f"An open listing with the same name, {nm} ({what}), is {round(dist)} m away. The place may never have closed, or it reopened."
                                    if kind == "same" else f"{nm} ({what}) is listed as open {round(dist)} m away. The building may have a new use.") + " Source: Overture Maps open listings, November 2026; check before going."
            n[kind] += 1
            if s.get("cd", 0) in soft: s["cd"] = CD[NEWC[1] if kind == "same" else NEWC[0]]
            continue
        if B and cat in BUILDING and s.get("s") != m["states"].index("ruins") and not re.search(r"\bsite\b|former .* site|now (deciduous|mixed|coniferous|old field|forest)", (s.get("l", "") + " " + nm0), re.I) \
                and not near_building(s["a"], s["o"]):
            x["Building check"] = "No building outline within 30 m in current map data (Overture buildings, November 2026). The building may have been demolished, or the point may be placed off the building."
            n["nobld"] += 1
            if s.get("cd", 0) in soft: s["cd"] = CD[NEWC[2]]
        if not x: s.pop("x")
    json.dump(d, open(p, "w"), separators=(",", ":"), ensure_ascii=False)
    print(p, "| same name open:", n["same"], "| reused:", n["reuse"], "| no building:", n["nobld"])
