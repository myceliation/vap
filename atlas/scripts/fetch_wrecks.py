"""Ships, wrecks, railcars, junkyards and other left-behind structures for the whole map area.

OpenStreetMap (Overpass, 3-degree tiles):
  ship and boat wrecks and hulks       historic=wreck, seamark:type=wreck (with the visible-at-low-tide and hulk details)
  aircraft wrecks                      historic=aircraft_wreck
  railcars and locomotives             historic=railway_car, historic=locomotive, historic=tram (static, stored or derelict)
  scrap and salvage yards              industrial=scrap_yard, landuse=... with scrap_yard, amenity=scrapyard
  drive-in theaters, closed            amenity=cinema + drive_in=yes when disused, and disused:amenity=cinema
  airfields, abandoned                 disused:/abandoned:aeroway=aerodrome, aeroway=aerodrome + disused/abandoned
  piers, abandoned                     man_made=pier + disused/abandoned/ruins, abandoned:man_made=pier
  lighthouses no longer lit            man_made=lighthouse + disused or operational=no
  canals and locks, abandoned          abandoned:/disused:waterway=canal|lock_gate, waterway=canal + abandoned/disused
  dams, breached or removed            waterway=dam + breached/disused, removed:/demolished:waterway=dam
  ski lifts, abandoned                 abandoned:/disused:aerialway, aerialway=* + disused/abandoned
  towers, silos and water tanks        man_made=tower|water_tower|silo|mast + disused/abandoned
Overture places (all places in the Northeast and the NJ core): businesses whose names say junkyard, salvage or scrap.
Output: raw/wrecks.json for add_status.py (core) and ne_regions.py (Northeast)."""
import json, os, re, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
EP = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
UA = {"User-Agent": "decay-atlas/1.0 (https://myceliation.github.io/vap/)"}
S0, W0, N0, E0 = 37.8, -80.6, 52.0, -59.5


def Q(b):
    p = ['nwr["historic"="wreck"]', 'nwr["seamark:type"="wreck"]', 'nwr["historic"="aircraft_wreck"]',
         'nwr["historic"~"^(railway_car|locomotive|tram)$"]', 'nwr["industrial"="scrap_yard"]', 'nwr["amenity"="scrapyard"]', 'nwr["landuse"="scrap_yard"]',
         'nwr["amenity"="cinema"]["drive_in"="yes"]', 'nwr["disused:amenity"="cinema"]', 'nwr["abandoned:amenity"="cinema"]',
         'nwr["disused:aeroway"="aerodrome"]', 'nwr["abandoned:aeroway"="aerodrome"]', 'nwr["aeroway"="aerodrome"]["disused"="yes"]', 'nwr["aeroway"="aerodrome"]["abandoned"="yes"]',
         'nwr["man_made"="pier"]["disused"="yes"]', 'nwr["man_made"="pier"]["abandoned"="yes"]', 'nwr["man_made"="pier"]["ruins"="yes"]', 'nwr["abandoned:man_made"="pier"]', 'nwr["ruins:man_made"="pier"]',
         'nwr["man_made"="lighthouse"]["disused"="yes"]', 'nwr["man_made"="lighthouse"]["operational"="no"]', 'nwr["disused:man_made"="lighthouse"]',
         'way["abandoned:waterway"="canal"]', 'way["disused:waterway"="canal"]', 'way["waterway"="canal"]["abandoned"="yes"]', 'way["waterway"="canal"]["disused"="yes"]', 'nwr["abandoned:waterway"="lock_gate"]',
         'nwr["waterway"="dam"]["breached"="yes"]', 'nwr["waterway"="dam"]["disused"="yes"]', 'nwr["removed:waterway"="dam"]', 'nwr["demolished:waterway"="dam"]',
         'nwr["abandoned:aerialway"]', 'nwr["disused:aerialway"]', 'nwr["aerialway"]["disused"="yes"]', 'nwr["aerialway"]["abandoned"="yes"]',
         'nwr["man_made"~"^(tower|water_tower|silo|mast|storage_tank)$"]["disused"="yes"]', 'nwr["man_made"~"^(tower|water_tower|silo|mast|storage_tank)$"]["abandoned"="yes"]',
         'nwr["abandoned:man_made"~"^(tower|water_tower|silo|mast)$"]', 'nwr["disused:man_made"~"^(tower|water_tower|silo|mast)$"]']
    return "[out:json][timeout:180];(" + "".join(f"{x}({b});" for x in p) + ");out center tags;"


def tile(b):
    for i in range(4):
        try:
            req = urllib.request.Request(EP, data=urllib.parse.urlencode({"data": Q(b)}).encode(), headers=UA)
            e = json.load(urllib.request.urlopen(req, timeout=240))["elements"]; print(b, len(e), flush=True); return e
        except Exception as ex: print("retry", b, ex, flush=True); time.sleep(20 * (i + 1))
    return []


def kind(t):
    v = " ".join(f"{k}={x}" for k, x in t.items())
    for k, rx in (("aircraft", r"aircraft_wreck"), ("ship", r"historic=wreck|seamark:type=wreck"), ("railcar", r"historic=(railway_car|locomotive|tram)"),
                  ("junkyard", r"scrap_?yard"), ("drivein", r"cinema"), ("airfield", r"aerodrome"), ("pier", r"=pier"), ("lighthouse", r"lighthouse"),
                  ("canal", r"canal|lock_gate"), ("dam", r"=dam\b"), ("skilift", r"aerialway"), ("tower", r"tower|silo|mast|storage_tank")):
        if re.search(rx, v): return k
    return None


tiles = [f"{la},{lo},{min(la + 3, N0)},{min(lo + 3, E0)}" for la in [S0 + 3 * i for i in range(5)] for lo in [W0 + 3 * j for j in range(8)] if la < N0 and lo < E0]
with ThreadPoolExecutor(max_workers=3) as ex: res = list(ex.map(tile, tiles))
out, seen, canal_names = [], set(), set()
for els in res:
    for e in els:
        k = (e["type"], e["id"])
        if k in seen: continue
        seen.add(k); t = e.get("tags", {})
        la, lo = (e.get("lat"), e.get("lon")) if "lat" in e else (e.get("center", {}).get("lat"), e.get("center", {}).get("lon"))
        if la is None: continue
        kd = kind(t)
        if not kd: continue
        if kd == "drivein" and not (t.get("drive_in") == "yes" or "drive" in (t.get("name") or t.get("old_name") or "").lower()): continue
        if kd == "canal":  # canals are split into many ways; one point per named canal and rounded place
            key = (t.get("name") or t.get("abandoned:name") or "") + f"{round(la, 2)},{round(lo, 2)}"
            if key in canal_names: continue
            canal_names.add(key)
        if kd == "ship" and t.get("wreck:visible_at_low_tide") == "no" and t.get("seamark:wreck:category") not in ("hulk", "showing_portion_of_hull"):
            vis = "underwater"
        else: vis = None
        life = next((x.split(":")[0] for x in t if x.split(":")[0] in ("disused", "abandoned", "demolished", "removed", "ruins")), None) or \
               ("disused" if t.get("disused") == "yes" else "abandoned" if t.get("abandoned") == "yes" else "breached" if t.get("breached") == "yes" else None)
        out.append({"src": "osm", "id": f"{e['type'][0]}{e['id']}", "lat": round(la, 6), "lon": round(lo, 6), "kind": kd, "life": life,
                    "name": t.get("name") or t.get("old_name") or t.get("abandoned:name") or t.get("wreck:name") or "", "underwater": vis == "underwater",
                    "tags": {k: v for k, v in t.items() if k in ("description", "wreck:date_sunk", "wreck:type", "wreck:visible_at_low_tide", "seamark:wreck:category", "start_date",
                                                                  "end_date", "operator", "railway:preserved", "access", "wikipedia", "wikidata", "height", "material")}})
print("osm", len(out), flush=True)
# Overture: junkyards and salvage yards by name
try:
    import duckdb
    c = duckdb.connect()
    for f in ("ne/raw/places_all.parquet", "raw/overture/all.parquet"):
        if not os.path.exists(f): continue
        cols = [r[0] for r in c.execute(f"describe select * from '{f}'").fetchall()]
        nc, cc = ("name" if "name" in cols else cols[0]), next((x for x in cols if "cat" in x), None)
        la_c = "lat" if "lat" in cols else None; lo_c = "lon" if "lon" in cols else None
        if not (la_c and lo_c): continue
        rows = c.execute(f"select {nc}, {la_c}, {lo_c} from '{f}' where regexp_matches(lower({nc}), 'junk ?yard|salvage yard|auto salvage|scrap (metal|yard|iron)|auto wreck|used auto parts|truck salvage|boat salvage|marine salvage')").fetchall()
        for n, la, lo in rows:
            if la is None: continue
            out.append({"src": "overture", "id": f"ov{round(la * 1e5)}_{round(lo * 1e5)}", "lat": round(la, 6), "lon": round(lo, 6), "kind": "junkyard", "life": None,
                        "name": n, "underwater": False, "tags": {"Listing": "Business listed in Overture Maps place data"}})
        print(f, "junkyards by name", len(rows), flush=True)
except Exception as e:
    print("overture step skipped:", e)
from collections import Counter
print("total", len(out), Counter(o["kind"] for o in out))
json.dump(out, open("raw/wrecks.json", "w"))
