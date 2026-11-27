"""Extra classes from OSM for the map region, per 1-degree tile (halved on failure), with bounds for size estimates."""
import pickle, json, subprocess, os, math, sys
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
URL = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
H = "mill|watermill|windmill|kiln|lime_kiln|charcoal_pile|furnace|forge|mine|mine_shaft|adit|ice_house|manor|mansion|farm|house|building|industrial|railway_station|school|church|chapel|monastery|tower|bridge|wreck|ship|aircraft|vehicle|tank|bunker|lighthouse|dam|fort|castle|quarry|factory|train_station|station|aqueduct|canal|lock|tollhouse|hospital|prison|camp|tunnel|wayside_shrine|archaeological_site"
def q(b):
    return (f'[out:json][timeout:240];('
            f'nwr["historic"~"^({H})$"]{b};'
            f'nwr["waterway"="dam"]{b};nwr["waterway"="weir"]["name"]{b};'
            f'nwr["leisure"="garden"]["garden:type"~"botanical|arboretum|residential|monastery"]{b};nwr["leisure"="garden"]["name"~"[Aa]rboretum|[Bb]otanic|[Ee]state|[Ss]unken|[Ff]ormal"]{b};nwr["name"~"[Aa]rboretum"]{b};'
            f'nwr["landuse"="landfill"]{b};nwr["landuse"="winter_sports"]{b};nwr["landuse"="quarry"]{b};'
            f'nwr["man_made"="tower"]["tower:type"~"observation|lookout|fire"]{b};nwr["man_made"~"^(adit|mineshaft|kiln|water_tower|lighthouse|wastewater_plant|works|silo|chimney|gasometer|reservoir_covered|bunker_silo|storage_tank)$"]["name"]{b};'
            f'nwr["amenity"="cinema"]["drive_in"="yes"]{b};nwr["name"~"[Dd]rive-?[Ii]n"]["amenity"~"cinema"]{b};'
            f'nwr["amenity"="library"]["name"~"Carnegie"]{b};nwr["aeroway"~"aerodrome|airstrip"]["name"]{b};'
            f'nwr["building"~"^(greenhouse|barn|silo|farm_auxiliary|stable|cowshed|hangar|grandstand|bunker|ruins)$"]["name"]{b};'
            f');out tags center bb qt;')
def get(y, x, s):
    b = f"({y},{x},{y+s},{x+s})"
    r = subprocess.run(["curl", "-s", "-m", "260", "--data-urlencode", "data=" + q(b), URL], capture_output=True, text=True)
    try: return json.loads(r.stdout)["elements"]
    except Exception: return None
for y in range(math.floor(y0), math.ceil(y1)):
    for x in range(math.floor(x0), math.ceil(x1)):
        fn = f"raw/classes/{y}_{x}.json"
        if os.path.exists(fn): continue
        e = get(y, x, 1)
        if e is None:
            e = []
            for dy in (0, .5):
                for dx in (0, .5):
                    p = get(y + dy, x + dx, .5)
                    if p is None: e = None; break
                    e += p
                if e is None: break
        if e is None: print("fail", y, x, flush=True); continue
        json.dump({"elements": e}, open(fn, "w")); print(y, x, len(e), flush=True)
out = {}
for f in [f for f in os.listdir("raw/classes") if f.endswith(".json")]:
    for e in json.load(open("raw/classes/" + f)).get("elements", []):
        bb = e.get("bounds"); c = e.get("center") or (e if "lat" in e else ({"lat": (bb["minlat"] + bb["maxlat"]) / 2, "lon": (bb["minlon"] + bb["maxlon"]) / 2} if bb else {}))
        if "lat" in c: out[e["type"][0] + str(e["id"])] = {"lat": c["lat"], "lon": c["lon"], "t": e.get("tags", {}), "bb": [bb["minlat"], bb["minlon"], bb["maxlat"], bb["maxlon"]] if bb else None}
json.dump(out, open("raw/osm_classes.json", "w")); print("features", len(out))
