"""Extra building classes for the whole map area (NJ core and the Northeast regions):
caves and rock shelters, castles, roller and ice rinks, indoor play centers and trampoline parks, water parks,
arcades and family fun centers, recreation centers, gyms and health clubs, bowling alleys, and (since November 2026)
closed summer, scout and church camps and closed lodges, clubs and social halls (hunting, fraternal, veterans, ethnic).

Sources
  - OpenStreetMap through Overpass, in 2-degree tiles. Caves (natural=cave_entrance) and castles (historic=castle,
    building=castle) are taken whatever their state. Rinks, play centers, water parks, gyms and the like are taken
    only when tagged disused, abandoned or demolished (lifecycle prefixes, or disused=yes / abandoned=yes).
  - Wikidata: items in the map area whose type is one of these classes, with their closing or demolition dates.
Output: raw/more_classes.json, used by add_status.py (core) and ne_regions.py (Northeast)."""
import json, time, urllib.parse, urllib.request, os
EP = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
UA = {"User-Agent": "decay-atlas/1.0 (https://myceliation.github.io/vap/)"}
S0, W0, N0, E0 = 37.8, -80.6, 52.0, -59.5   # Maryland to Labrador
LIFE = "disused|abandoned|demolished|was|razed|ruins"
REC = "ice_rink|water_park|trampoline_park|amusement_arcade|bowling_alley|sports_centre|fitness_centre|indoor_play|playground|miniature_golf|adult_gaming_centre|sports_hall|golf_course|stadium|track|horse_riding|swimming_pool|pitch|marina|racetrack"
NL = "bar|pub|nightclub|stripclub|biergarten|casino|swingerclub|love_hotel|brothel|music_venue|dancing_school"  # nightlife and adult venues
LK = ("disused", "abandoned", "demolished", "was")
from kinds import OSM_SHOP, OSM_THEATRE, OSM_DAYCARE, OSM_MARKET   # bookstores, video/game/collector shops, flea markets, theaters, daycares (Dec 2026)
STA = f"{OSM_THEATRE}|{OSM_DAYCARE}|{OSM_MARKET}"
def Q(b):
    parts = ['nwr["natural"="cave_entrance"]', 'nwr["historic"="castle"]', 'nwr["building"="castle"]']
    for k in LK:
        parts += [f'nwr["{k}:leisure"~"^({REC}|summer_camp)$"]', f'nwr["{k}:amenity"~"^(community_centre|gym|social_centre)$"]', f'nwr["{k}:shop"="fitness"]',
                  f'nwr["{k}:club"]', f'nwr["{k}:tourism"~"^(camp_site|wilderness_hut|alpine_hut|museum|gallery)$"]',
                  f'nwr["{k}:amenity"~"^(library|arts_centre|archive|place_of_worship|monastery)$"]', f'nwr["{k}:amenity"~"^({NL})$"]', f'nwr["{k}:shop"="erotic"]', f'nwr["{k}:shop"~"^({OSM_SHOP})$"]', f'nwr["{k}:amenity"~"^({STA})$"]', f'nwr["{k}:building"="warehouse"]', f'nwr["{k}:amenity"="research_institute"]', f'nwr["{k}:office"="research"]', f'nwr["{k}:man_made"="observatory"]', f'nwr["{k}:building"~"^(church|chapel|cathedral|monastery|convent|temple|synagogue|mosque|museum|library)$"]']
    parts += [f'nwr["leisure"~"^({REC}|summer_camp)$"]["disused"="yes"]', f'nwr["leisure"~"^({REC}|summer_camp)$"]["abandoned"="yes"]', 'nwr["amenity"="community_centre"]["disused"="yes"]',
              'nwr["club"]["disused"="yes"]', 'nwr["club"]["abandoned"="yes"]', 'nwr["amenity"="social_centre"]["disused"="yes"]',
              'nwr["building"~"^(construction|unfinished)$"]["abandoned"="yes"]', f'nwr["amenity"~"^({NL})$"]["disused"="yes"]', f'nwr["amenity"~"^({NL})$"]["abandoned"="yes"]',
              'nwr["shop"="erotic"]["disused"="yes"]', f'nwr["shop"~"^({OSM_SHOP})$"]["disused"="yes"]', f'nwr["shop"~"^({OSM_SHOP})$"]["abandoned"="yes"]',
              'nwr["building"="warehouse"]["abandoned"="yes"]', 'nwr["building"="warehouse"]["disused"="yes"]', 'nwr["man_made"="observatory"]["disused"="yes"]', 'nwr["man_made"="observatory"]["abandoned"="yes"]',
              'nwr["amenity"="research_institute"]["disused"="yes"]', 'nwr["amenity"="research_institute"]["abandoned"="yes"]',
              f'nwr["amenity"~"^({STA})$"]["disused"="yes"]', f'nwr["amenity"~"^({STA})$"]["abandoned"="yes"]',
              'nwr["man_made"~"^(mast|tower|communications_tower)$"]["disused"="yes"]', 'nwr["man_made"~"^(mast|tower|communications_tower)$"]["abandoned"="yes"]',
              'nwr["tourism"~"^(museum|gallery)$"]["disused"="yes"]', 'nwr["amenity"~"^(library|arts_centre|place_of_worship|monastery)$"]["disused"="yes"]',
              'nwr["amenity"~"^(library|arts_centre|place_of_worship|monastery)$"]["abandoned"="yes"]', 'nwr["building"~"^(church|chapel|cathedral|monastery|convent)$"]["abandoned"="yes"]']
    return "[out:json][timeout:180];(" + "".join(f"{x}({b});" for x in parts) + ");out center tags;"


def overpass(b):
    for tries in range(4):
        try:
            req = urllib.request.Request(EP, data=urllib.parse.urlencode({"data": Q(b)}).encode(), headers=UA)
            return json.load(urllib.request.urlopen(req, timeout=240))["elements"]
        except Exception as e:
            print("  retry", b, e); time.sleep(20 * (tries + 1))
    return []


def kind_of(t):
    v = " ".join(f"{k}={x}" for k, x in t.items()).lower()
    for k, rx in (("sport", "golf_course|stadium|track|horse_riding|swimming_pool|pitch|marina|racetrack|sports_centre|ice_rink"),
                  ("unfinished", "building=construction|unfinished"), ("nightlife", "amenity=(bar|pub|nightclub|stripclub|biergarten|casino|swingerclub|love_hotel|brothel|music_venue)|shop=erotic"), ("tower", "mast|communications_tower|man_made=tower"),
                  ("warehouse", "building=warehouse"), ("lab", "research_institute|office=research|man_made=observatory"), ("daycare", "amenity=(kindergarten|childcare)"), ("theatre", "amenity=(cinema|theatre)"), ("market", "amenity=marketplace"), ("shop", f"shop=({OSM_SHOP})"),
                  ("collection", "museum|gallery|library|arts_centre|archive"), ("worship", "place_of_worship|monastery|church|chapel|cathedral|convent|synagogue|temple|mosque"),
                  ("camp", "summer_camp|camp_site|wilderness_hut|alpine_hut|club=scout"), ("lodge", "club=|social_centre|freemasonry|veterans"), ("cave", "cave_entrance"), ("castle", "castle"), ("rink", "ice_rink|skating"), ("waterpark", "water_park"),
                  ("play", "trampoline|indoor_play|playground|amusement_arcade|miniature_golf|adult_gaming"), ("bowling", "bowling"),
                  ("gym", "fitness|gym|=sports\b"), ("rec", "community_centre|sports_centre|sports_hall|stadium")):
        if __import__("re").search(rx, v): return k
    return "rec"


out, seen = [], set()
os.makedirs("raw", exist_ok=True)
from concurrent.futures import ThreadPoolExecutor
tiles = [f"{la},{lo},{min(la + 3, N0)},{min(lo + 3, E0)}" for la in [S0 + 3 * i for i in range(int((N0 - S0) / 3) + 1)] for lo in [W0 + 3 * j for j in range(int((E0 - W0) / 3) + 1)] if la < N0 and lo < E0]
def tile(b):
    els = overpass(b); print(b, len(els), flush=True); return els
with ThreadPoolExecutor(max_workers=3) as ex:
    results = list(ex.map(tile, tiles))
for els in results:
        for e in els:
            key = (e["type"], e["id"])
            if key in seen: continue
            seen.add(key); t = e.get("tags", {})
            la, lo = (e.get("lat"), e.get("lon")) if "lat" in e else (e.get("center", {}).get("lat"), e.get("center", {}).get("lon"))
            if la is None: continue
            life = next((k.split(":")[0] for k in t if ":" in k and k.split(":")[0] in LIFE.split("|")), None) or \
                   ("disused" if t.get("disused") == "yes" else "abandoned" if t.get("abandoned") == "yes" else None)
            out.append({"src": "osm", "id": f"{e['type'][0]}{e['id']}", "lat": round(la, 6), "lon": round(lo, 6), "kind": kind_of(t), "life": life,
                        "name": t.get("name") or t.get("old_name") or t.get("was:name") or "", "ruins": t.get("ruins") == "yes" or t.get("castle_type") == "ruins",
                        "tags": {k: v for k, v in t.items() if k in ("historic", "castle_type", "building", "leisure", "sport", "natural", "cave", "access", "start_date", "end_date",
                                                                     "description", "wikidata", "wikipedia", "website", "heritage") or ":" in k and k.split(":")[0] in LIFE.split("|")}})
print("osm", len(out), flush=True)

# Wikidata: types whose English label names one of the classes
SPARQL = """SELECT ?x ?xLabel ?cl ?coord ?end ?art WHERE {
 SERVICE wikibase:box { ?x wdt:P625 ?coord. bd:serviceParam wikibase:cornerSouthWest "Point(%s %s)"^^geo:wktLiteral. bd:serviceParam wikibase:cornerNorthEast "Point(%s %s)"^^geo:wktLiteral. }
 ?x wdt:P31 ?c. ?c rdfs:label ?cl. FILTER(lang(?cl)="en")
 FILTER(REGEX(?cl, "^(cave|show cave|sea cave|lava tube|rock shelter|castle|castle ruin|château|roller rink|roller skating rink|ice rink|skating rink|water park|indoor water park|trampoline park|family entertainment center|amusement arcade|bowling alley|recreation center|community center|gymnasium|fitness centre|health club|sports centre)$", "i"))
 OPTIONAL { ?x wdt:P576 ?end } OPTIONAL { ?x wdt:P3999 ?end } OPTIONAL { ?art schema:about ?x; schema:isPartOf <https://en.wikipedia.org/> }
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""
wd = 0
lat = S0
while lat < N0:
    lon = W0
    while lon < E0:
        q = SPARQL % (lon, lat, min(lon + 4, E0), min(lat + 4, N0))
        try:
            req = urllib.request.Request("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q, "format": "json"}), headers={**UA, "Accept": "application/sparql-results+json"})
            rows = json.load(urllib.request.urlopen(req, timeout=120))["results"]["bindings"]
        except Exception as e:
            print("wikidata", lat, lon, e); rows = []
        for r in rows:
            qid = r["x"]["value"].rsplit("/", 1)[1]
            if ("wd", qid) in seen: continue
            seen.add(("wd", qid))
            lo, la = map(float, r["coord"]["value"].replace("Point(", "").rstrip(")").split())
            cl = r["cl"]["value"].lower()
            k = "cave" if "cave" in cl or "rock shelter" in cl or "lava" in cl else "castle" if "castle" in cl or "château" in cl else "rink" if "rink" in cl else \
                "waterpark" if "water park" in cl else "play" if "trampoline" in cl or "entertainment" in cl or "arcade" in cl else "bowling" if "bowling" in cl else \
                "gym" if "gym" in cl or "fitness" in cl or "health club" in cl else "rec"
            out.append({"src": "wikidata", "id": qid, "lat": round(la, 6), "lon": round(lo, 6), "kind": k, "life": "closed" if r.get("end") else None,
                        "name": r["xLabel"]["value"], "ruins": "ruin" in cl, "tags": {"type": cl, "end": (r.get("end") or {}).get("value", "")[:10], "article": (r.get("art") or {}).get("value", "")}})
            wd += 1
        lon += 4; time.sleep(1)
    lat += 4
from collections import Counter
print("total", len(out), "wikidata", wd, Counter((o["kind"], bool(o["life"])) for o in out))
json.dump(out, open("raw/more_classes.json", "w"))
