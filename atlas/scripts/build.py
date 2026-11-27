"""Build sites.json, lines.json, base.json for the Decay Atlas from raw Overpass/Wikipedia pulls."""
import json, glob, re, pickle, math, sys, os
from collections import Counter
from shapely.geometry import LineString, Point, Polygon, MultiPolygon, box, shape, mapping
from shapely.ops import unary_union, polygonize, linemerge
from shapely.strtree import STRtree
sys.path.insert(0, os.path.dirname(__file__))
from geo import rel_polygon

OUT = "site/data"
os.makedirs(OUT, exist_ok=True)
REGION = pickle.load(open("raw/region.pkl", "rb"))
UNION = pickle.load(open("raw/union.pkl", "rb"))
UB = UNION.buffer(0.004)
CTREE = STRtree([c["poly"] for c in REGION])

def county_of(pt):
    for i in CTREE.query(pt):
        if REGION[i]["poly"].contains(pt):
            return int(i)
    # near-shore points
    i = CTREE.nearest(pt)
    return int(i) if REGION[i]["poly"].distance(pt) < 0.01 else None

# ---------------------------------------------------------------- sites
FEAT = ("amenity shop building railway aeroway man_made leisure tourism office craft healthcare power "
        "military landuse historic place highway bridge waterway sport club emergency public_transport "
        "barrier bunker_type").split()
SKIP_VAL = {
    "railway": {"level_crossing", "crossing", "switch", "signal", "buffer_stop", "milestone", "railway_crossing",
                "derail", "owner_change", "border", "turntable_x", "stop", "tram_stop_position"},
    "highway": {"bus_stop", "traffic_signals", "crossing", "stop", "give_way", "street_lamp", "turning_circle",
                "speed_camera", "motorway_junction", "elevator"},
    "public_transport": {"stop_position", "platform"},
    "power": {"line", "minor_line", "tower", "pole", "cable", "portal", "insulator", "catenary_mast"},
    "man_made": {"pipeline", "cutline", "survey_point", "embankment", "street_cabinet", "utility_pole", "manhole"},
    "amenity": {"parking_space", "parking_entrance", "bicycle_parking", "bench", "waste_basket", "vending_machine",
                "post_box", "telephone", "atm", "charging_station", "recycling", "drinking_water", "letter_box",
                "waste_disposal", "bicycle_rental", "loading_dock", "fire_hydrant"},
    "barrier": set(), "landuse": {"railway"},
}
RAIL_LINE = {"rail", "tram", "light_rail", "subway", "narrow_gauge", "abandoned", "disused", "monorail",
             "funicular", "miniature", "preserved", "spur", "yard", "siding", "construction"}
HWY_LINE = {"residential", "service", "track", "path", "footway", "primary", "secondary", "tertiary", "unclassified",
            "yes", "trunk", "motorway", "road", "cycleway", "bridleway", "steps", "living_street", "motorway_link",
            "trunk_link", "primary_link", "secondary_link", "tertiary_link", "pedestrian", "raceway"}

BUSINESS_AMEN = set("""restaurant fast_food cafe bar pub bank fuel pharmacy cinema nightclub car_wash ice_cream
marketplace biergarten food_court casino theatre car_rental dentist doctors veterinary bureau_de_change
money_transfer laundry dry_cleaning shop stripclub driving_school internet_cafe arts_centre events_venue
gambling motorcycle_rental boat_rental hookah_lounge payday_loan""".split())
INST_AMEN = set("""school college university hospital clinic place_of_worship prison library post_office
fire_station police townhall courthouse community_centre kindergarten nursing_home social_facility monastery
childcare grave_yard public_building orphanage sanatorium social_centre music_school language_school
research_institute ranger_station""".split())
REC_AMEN = {"shelter", "swimming_pool", "bbq", "toilets", "fountain", "picnic_site", "hunting_stand", "lifeguard"}
TRANS_AMEN = {"ferry_terminal", "bus_station", "parking", "taxi"}
INST_BLD = {"church", "school", "hospital", "chapel", "cathedral", "college", "university", "public", "civic",
            "government", "fire_station", "temple", "synagogue", "mosque", "dormitory", "train_station", "prison",
            "kindergarten", "monastery", "convent", "sanatorium"}
IND_BLD = {"industrial", "warehouse", "factory", "storage_tank", "silo", "manufacture", "hangar", "barn",
           "farm_auxiliary", "greenhouse", "power", "water_tower", "service", "shed", "garage", "garages",
           "transformer_tower", "chimney", "mill", "boathouse", "stable", "cowshed", "digester", "tower"}
BUS_BLD = {"retail", "commercial", "hotel", "office", "supermarket", "kiosk", "motel"}
REC_LEIS_BUS = {"fitness_centre", "bowling_alley", "amusement_arcade", "dance", "adult_gaming_centre",
                "sauna", "escape_game", "trampoline_park", "tanning_salon"}

CATS = [
    ("business", "Closed businesses"),
    ("building", "Abandoned buildings"),
    ("ruins", "Ruins"),
    ("institution", "Schools, churches, hospitals"),
    ("industry", "Industry and brownfields"),
    ("transport", "Rail, air and water relics"),
    ("recreation", "Parks, camps and resorts"),
    ("military", "Military sites"),
    ("lost", "Ghost towns and lost places"),
]
CI = {k: i for i, (k, _) in enumerate(CATS)}
STATES = ["abandoned", "disused", "ruins", "vacant", "brownfield", "documented"]
SI = {k: i for i, k in enumerate(STATES)}

def human(v):
    v = v.replace("_", " ").replace(";", ", ")
    return v

def descriptor(t):
    """Return (state, key, value) describing what decayed, or None."""
    for k, v in t.items():
        m = re.match(r"^(abandoned|disused|ruins):(.+)$", k)
        if m and m.group(2) in FEAT:
            return (m.group(1), m.group(2), v)
    for st in ("abandoned", "disused", "ruins"):
        v = t.get(st)
        if v and v not in ("no",):
            for fk in FEAT:
                if fk in t and fk != "historic":
                    return (st, fk, t[fk])
            if v not in ("yes",):
                return (st, "man_made" if v in ("pier", "bridge", "tower", "dam") else "thing", v)
            return (st, "thing", "yes")
    if t.get("historic") == "ruins":
        return ("ruins", "ruins", t.get("ruins") if t.get("ruins") not in (None, "yes") else (t.get("building") or "yes"))
    b = t.get("building")
    if b in ("ruins", "collapsed"):
        return ("ruins", "building", "yes")
    if b in ("abandoned", "derelict", "damaged"):
        return ("abandoned", "building", "yes")
    if t.get("shop") == "vacant":
        return ("vacant", "shop", "vacant")
    if t.get("vacant") == "yes":
        for fk in ("shop", "amenity", "building", "office"):
            if fk in t:
                return ("vacant", fk, t[fk])
        return ("vacant", "thing", "yes")
    if t.get("landuse") == "brownfield":
        return ("brownfield", "landuse", "brownfield")
    if t.get("historic") == "ghost_town":
        return ("abandoned", "place", "ghost_town")
    if t.get("historic") in ("mine", "mine_shaft", "adit", "charcoal_pile", "kiln", "furnace"):
        return ("abandoned", "historic", t["historic"])
    return None

def classify(st, k, v, t):
    if st == "brownfield":
        return "industry"
    if t.get("military") or k == "military" or t.get("landuse") == "military" or v in ("bunker", "military") \
            or t.get("building") == "bunker" or t.get("historic") in ("fort", "battery"):
        return "military"
    if k in ("place",) or v == "ghost_town" or t.get("historic") == "ghost_town":
        return "lost"
    if k == "ruins" or (st == "ruins"):
        return "ruins"
    if k in ("shop", "office", "craft"):
        return "business"
    if k == "healthcare":
        return "institution" if v in ("hospital", "clinic", "rehabilitation") else "business"
    if k == "amenity":
        if v in BUSINESS_AMEN: return "business"
        if v in INST_AMEN: return "institution"
        if v in REC_AMEN: return "recreation"
        if v in TRANS_AMEN: return "transport"
        return "building"
    if k == "tourism":
        return "business" if v in ("hotel", "motel", "guest_house", "hostel", "apartment", "chalet") else "recreation"
    if k in ("leisure", "sport", "club"):
        return "business" if v in REC_LEIS_BUS else "recreation"
    if k in ("railway", "aeroway", "public_transport", "bridge") or (k == "man_made" and v in ("pier", "bridge", "lighthouse", "breakwater", "groyne", "quay")):
        return "transport"
    if k == "highway":
        return "transport"
    if k in ("man_made", "power", "landuse", "historic", "waterway"):
        if k == "landuse" and v in ("recreation_ground", "farmland", "orchard", "grass", "meadow", "forest"):
            return "recreation"
        if k == "landuse" and v in ("residential",):
            return "building"
        if k == "landuse" and v in ("retail", "commercial"):
            return "business"
        return "industry"
    if k == "building":
        bt = t.get("building") if v == "yes" else v
        if bt in INST_BLD: return "institution"
        if bt in IND_BLD: return "industry"
        if bt in BUS_BLD: return "business"
        return "building"
    if k == "emergency":
        return "institution"
    return "building"

LABEL_STATE = {"abandoned": "Abandoned", "disused": "Disused", "ruins": "Ruined", "vacant": "Vacant",
               "brownfield": "Brownfield"}
def label(st, k, v, t, cat):
    if st == "brownfield": return "Brownfield"
    if v == "ghost_town": return "Ghost town"
    if k == "shop" and v == "vacant": return "Vacant storefront"
    if st == "vacant": return "Vacant " + (human(v) if v not in ("yes",) else (k if k != "thing" else "property"))
    if k == "ruins" or (st == "ruins" and v in ("yes",)):
        return "Ruins" + ("" if v in ("yes", "building") else " of " + human(v))
    noun = human(v)
    if v == "yes":
        noun = {"shop": "shop", "building": human(t.get("building", "building")) if t.get("building") not in (None, "yes", "abandoned", "derelict", "damaged", "ruins") else "building",
                "office": "office", "amenity": "facility", "thing": "feature", "railway": "railway feature",
                "leisure": "leisure facility", "tourism": "tourist site", "man_made": "structure"}.get(k, human(k))
    if k == "shop" and v not in ("yes",):
        noun = noun + " shop" if v in ("clothes", "convenience", "beauty", "gift", "craft", "variety_store", "mobile_phone", "furniture", "shoes", "bicycle", "deli", "car_repair", "cannabis", "chemist", "bakery", "hairdresser", "department_store", "supermarket") and not noun.endswith(("store", "shop", "market", "dresser", "bakery", "deli", "chemist", "repair")) else noun
        noun = {"clothes shop": "clothing store", "car repair": "auto repair shop", "chemist": "drugstore",
                "convenience shop": "convenience store", "variety store": "variety store", "cannabis shop": "cannabis dispensary",
                "deli": "deli", "mobile phone shop": "phone store", "department store": "department store"}.get(noun, noun)
    if k == "building" and v == "house": noun = "house"
    noun = {"fast food": "fast-food restaurant", "fuel": "gas station", "generator": "power generator", "plant": "power plant",
            "pitch": "sports field", "industrial": "industrial site", "farmland": "farmland", "ruins": "ruins", "feature": "structure",
            "place of worship": "church or temple", "fitness centre": "gym", "beauty shop": "beauty salon", "hairdresser": "hair salon",
            "interior decoration": "decor shop", "monitoring station": "monitoring station", "camp site": "campground",
            "swimming pool": "swimming pool", "theme park": "amusement park", "attraction": "attraction", "craft shop": "craft shop",
            "car": "car dealership", "doityourself": "hardware store", "hardware": "hardware store", "alcohol": "liquor store",
            "taxiway": "airfield taxiway", "runway": "airfield runway", "aerodrome": "airfield", "station": "station"}.get(noun, noun)
    if noun == "ruins": return "Ruins"
    pre = {"abandoned": "Abandoned", "disused": "Former", "ruins": "Ruined"}.get(st, "Former")
    if cat == "business": pre = "Closed" if st == "disused" else "Abandoned"
    if k == "railway" and v == "station": noun = "rail station"
    return f"{pre} {noun}"

def first(t, keys):
    for k in keys:
        if t.get(k): return t[k]
    return ""

def centroid_and_area(e):
    if e["type"] == "node":
        return Point(e["lon"], e["lat"]), 0, None
    if e["type"] == "way":
        g = [(p["lon"], p["lat"]) for p in e.get("geometry", []) if p]
        if len(g) < 2: return None, 0, None
        if len(g) >= 4 and g[0] == g[-1]:
            p = Polygon(g)
            if not p.is_valid: p = p.buffer(0)
            return p.representative_point() if not p.is_empty else Point(g[0]), p.area, p
        ls = LineString(g)
        return ls.interpolate(0.5, normalized=True), 0, ls
    if e["type"] == "relation":
        try:
            p = rel_polygon(e)
        except Exception:
            p = None
        if p is not None and not p.is_empty:
            return p.representative_point(), p.area, p
        b = e.get("bounds")
        if b: return Point((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2), 0, None
        return None, 0, None

def acres(deg2, lat):
    m2 = deg2 * (111320 ** 2) * math.cos(math.radians(lat))
    return m2 / 4046.86

els = {}
for f in sorted(glob.glob("raw/w/*.json")):
    for e in json.load(open(f))["elements"]:
        els[(e["type"], e["id"])] = e
print("raw elements", len(els))

sites, rails, roads = [], [], []
skipped = Counter(); catc = Counter()
def simplify_line(e, tol=0.00006):
    g = [(p["lon"], p["lat"]) for p in e.get("geometry", []) if p]
    if len(g) < 2: return None
    ls = LineString(g)
    if not ls.intersects(UB): return None
    ls = ls.simplify(tol, preserve_topology=False)
    return [[round(y, 5), round(x, 5)] for x, y in ls.coords]

for (ty, i), e in els.items():
    t = e.get("tags", {})
    # linear rail
    rv = t.get("railway"); arv = t.get("abandoned:railway") or t.get("disused:railway") or t.get("razed:railway")
    if ty == "way" and (rv == "abandoned" or rv == "disused" or (arv in RAIL_LINE and not t.get("building"))):
        g = e.get("geometry", [])
        closed = len(g) > 3 and g[0] == g[-1]
        if not closed:
            c = simplify_line(e)
            if c:
                st = "disused" if (rv == "disused" or t.get("disused:railway")) else "abandoned"
                rails.append({"i": f"w{i}", "n": first(t, ["name", "abandoned:name", "disused:name", "old_name", "operator", "abandoned:operator", "old_railway_operator"]),
                              "s": SI[st], "k": human(arv or "rail"), "g": c})
            continue
    hv = t.get("abandoned:highway") or t.get("disused:highway")
    if ty == "way" and (hv in HWY_LINE or (t.get("highway") in HWY_LINE and t.get("abandoned") == "yes") or t.get("highway") == "abandoned"):
        g = e.get("geometry", [])
        if not (len(g) > 3 and g[0] == g[-1]):
            c = simplify_line(e)
            if c:
                roads.append({"i": f"w{i}", "n": first(t, ["name", "abandoned:name", "old_name", "disused:name", "ref", "old_ref"]),
                              "k": human(hv or t.get("highway", "road")), "g": c})
            continue
    if ty == "way" and set(t) <= {"abandoned", "source", "note", "fixme", "description"} and t.get("abandoned") == "yes":
        g = e.get("geometry", [])
        if g and not (len(g) > 3 and g[0] == g[-1]):
            c = simplify_line(e)
            if c: roads.append({"i": f"w{i}", "n": "", "k": "untagged abandoned line", "g": c})
            continue
    d = descriptor(t)
    if not d:
        skipped["nodesc"] += 1; continue
    st, k, v = d
    if v in SKIP_VAL.get(k, ()):
        skipped[f"{k}={v}"] += 1; continue
    if k in ("power",) and ty == "way" and not (e.get("geometry") and e["geometry"][0] == e["geometry"][-1]):
        skipped["powerline"] += 1; continue
    if k in ("cycleway", "route"):
        continue
    pt, area, geom = centroid_and_area(e)
    if pt is None: skipped["nogeom"] += 1; continue
    if not UB.contains(pt): skipped["outside"] += 1; continue
    cat = classify(st, k, v, t)
    rec = {"i": ty[0] + str(i), "a": round(pt.y, 5), "o": round(pt.x, 5), "c": CI[cat], "s": SI[st],
           "l": label(st, k, v, t, cat)}
    nm = first(t, ["name", "disused:name", "abandoned:name", "ruins:name", "old_name", "was:name", "brand", "disused:brand", "abandoned:brand", "operator"])
    if nm: rec["n"] = nm
    hn, stt = t.get("addr:housenumber", ""), t.get("addr:street", "")
    city = t.get("addr:city", "")
    ad = " ".join(x for x in (hn, stt) if x)
    if city: ad = (ad + ", " if ad else "") + city
    if ad: rec["d"] = ad
    x = {}
    for kk, lab in (("start_date", "Built"), ("end_date", "Closed"), ("disused:end_date", "Closed"), ("abandoned:end_date", "Closed"),
                    ("check_date", "Last checked"), ("survey:date", "Surveyed"), ("description", "Description"),
                    ("note", "Note"), ("heritage", "Heritage"), ("historic:civilization", "Era"), ("inscription", "Inscription"),
                    ("ruins:building", "Former building"), ("building:levels", "Floors"), ("material", "Material")):
        if t.get(kk) and lab not in x: x[lab] = t[kk][:300]
    if t.get("wikipedia"): rec["w"] = t["wikipedia"]
    if t.get("wikidata"): rec["q"] = t["wikidata"]
    if x: rec["x"] = x
    if area:
        ac = acres(area, pt.y)
        if ac >= 0.05: rec["A"] = round(ac, 1) if ac < 100 else round(ac)
    ci = county_of(pt)
    if ci is None: skipped["nocounty"] += 1; continue
    rec["k"] = ci
    sites.append(rec); catc[cat] += 1

# Wikipedia documented sites
for w in json.load(open("raw/wiki_in.json")):
    if "Psychiatric" in w["cat"]: continue
    pt = Point(w["lon"], w["lat"])
    ci = county_of(pt)
    if ci is None: continue
    wc = w["cat"]
    MAP = [("Ghost towns", "lost", "Ghost town"), ("Former populated", "lost", "Former settlement"),
           ("amusement parks", "recreation", "Defunct amusement park"), ("ski areas", "recreation", "Defunct ski area"),
           ("Borscht", "recreation", "Borscht Belt resort"), ("hospitals", "institution", "Defunct hospital"),
           ("prisons", "institution", "Defunct prison"), ("airports", "transport", "Defunct airport"),
           ("shopping malls", "business", "Dead mall"), ("casino", "business", "Defunct casino hotel"),
           ("Nike", "military", "Nike missile site"), ("Ruins", "ruins", "Ruins"), ("universities", "institution", "Defunct college")]
    cat, sub = "building", "Documented site"
    for key, c_, l_ in MAP:
        if key in wc: cat, sub = c_, l_; break
    rec = {"i": "wp" + str(abs(hash(w["t"])) % 10**8), "a": round(w["lat"], 5), "o": round(w["lon"], 5), "c": CI[cat],
           "s": SI["documented"], "l": sub, "n": w["t"], "w": "en:" + w["t"], "k": ci}
    if w.get("d"): rec["x"] = {"Summary": w["d"]}
    sites.append(rec); catc[cat] += 1

print("sites", len(sites), catc)
print("rails", len(rails), "roads", len(roads))
print("skipped", skipped.most_common(25))

counties = [{"n": c["name"], "st": {"New Jersey": "NJ", "New York": "NY", "Pennsylvania": "PA", "Delaware": "DE",
             "Maryland": "MD", "Connecticut": "CT"}.get(c["state"], c["state"]), "r": c["ring"]} for c in REGION]
meta = {"cats": CATS, "states": STATES, "counties": counties, "built": "2026-11-26",
        "bounds": [round(UNION.bounds[1], 3), round(UNION.bounds[0], 3), round(UNION.bounds[3], 3), round(UNION.bounds[2], 3)]}
json.dump({"meta": meta, "sites": sites}, open(f"{OUT}/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
json.dump({"rails": rails, "roads": roads}, open(f"{OUT}/lines.json", "w"), separators=(",", ":"), ensure_ascii=False)
pickle.dump(catc, open("raw/catc.pkl", "wb"))
