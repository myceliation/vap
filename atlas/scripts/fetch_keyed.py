#!/usr/bin/env python3
"""Keyed sources for the Decay Atlas, run on Guy's PC (keys come from Documents\\Claude\\api-keys.json via keys.py
and never leave this machine; only the resulting data goes into the build).

  python fetch_keyed.py mindat      -> data/raw/mindat/localities.json   mines, quarries, prospects and pits (Mindat.org)
  python fetch_keyed.py nativeland  -> data/raw/nativeland/territories.json   Indigenous territory outlines (Native Land Digital)

Mindat: localities in the Northeast states and Atlantic Canada whose names mark a working (mine, quarry, prospect,
pit, shaft, adit, furnace, kiln, works). Most old Northeast mines are long closed, but Mindat does not record
whether a site is active, so each place says "status not recorded". Data (c) Hudson Institute of Mineralogy,
CC BY-NC-SA for non-commercial use; credit Mindat.org and link each locality.
Native Land: territory outlines only, for a "Traditional territory" line on each card. Native Land Digital says
its maps are not authoritative or legal boundaries; the card says so.
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from keys import key
HERE = os.path.dirname(os.path.abspath(__file__)); RAW = os.path.join(HERE, "..", "..", "data", "raw")
UA = {"User-Agent": "decay-atlas/1.0 (myceliation.github.io/vap)"}
def get(u, h={}):
    for t in range(4):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={**UA, **h}), timeout=120))
        except Exception as e:
            print("  retry", str(e)[:80], flush=True); time.sleep(5 * (t + 1))
    raise SystemExit("gave up on " + u.split("?")[0])

WORK = re.compile(r"\b(mine|mines|quarry|quarries|prospect|pit|pits|shaft|adit|furnace|kiln|kilns|works|diggings|tunnel|level|opening|cut)\b", re.I)
REGIONS = ["New Jersey", "New York", "Pennsylvania", "Delaware", "Maryland", "Connecticut", "Rhode Island", "Massachusetts",
           "Vermont", "New Hampshire", "Maine", "District of Columbia", "Quebec", "New Brunswick", "Nova Scotia", "Prince Edward Island"]

def mindat(regions=None, budget=160):
    """Resumable: each region is cached in data/raw/mindat/part_<region>.json; pages within a region resume from a cursor."""
    H = {"Authorization": "Token " + key("MINDAT_KEY")}
    if not key("MINDAT_KEY"): raise SystemExit("no MINDAT_KEY")
    D = os.path.join(RAW, "mindat"); os.makedirs(D, exist_ok=True); t0 = time.time()
    for reg in regions or REGIONS:
        part = os.path.join(D, "part_" + reg.replace(" ", "_") + ".json")
        st = json.load(open(part)) if os.path.exists(part) else {"next": None, "rows": {}, "done": False}
        if st["done"]: continue
        country = "Canada" if reg in ("Quebec", "New Brunswick", "Nova Scotia", "Prince Edward Island") else "USA"
        url = st["next"] or "https://api.mindat.org/v1/localities/?" + urllib.parse.urlencode({"txt": reg, "country": country, "page_size": 1000,
              "fields": "id,txt,latitude,longitude,locality_type,description_short,elements"})
        while url:
            if time.time() - t0 > budget:
                st["next"] = url; json.dump(st, open(part, "w")); print(f"{reg}: paused with {len(st['rows'])} so far; run again to continue", flush=True); return False
            d = get(url, H)
            for r in d.get("results", []):
                full = r.get("txt") or ""; name = full.split(",")[0]
                if f", {reg}," not in full + "," or not r.get("latitude") or not WORK.search(name): continue
                st["rows"][str(r["id"])] = {"id": r["id"], "name": name, "full": full, "lat": r["latitude"], "lon": r["longitude"],
                                            "about": (r.get("description_short") or "")[:300], "elements": (r.get("elements") or "").strip("-").replace("-", " ")}
            url = d.get("next"); time.sleep(0.5)
        st.update(done=True, next=None); json.dump(st, open(part, "w")); print(f"{reg}: {len(st['rows'])} workings", flush=True)
    rows = {}
    for f in os.listdir(D):
        if f.startswith("part_"): rows.update(json.load(open(os.path.join(D, f)))["rows"])
    json.dump({"source": "https://www.mindat.org", "fetched": time.strftime("%Y-%m-%d"), "rows": list(rows.values())}, open(os.path.join(D, "localities.json"), "w"))
    print("Mindat workings kept:", len(rows)); return True

def nativeland():
    k = key("NATIVE_LAND_KEY")
    d = get("https://native-land.ca/api/index.php?" + urllib.parse.urlencode({"maps": "territories", "key": k}))
    keep = []
    for f in (d["features"] if isinstance(d, dict) else d):   # keep outlines that touch the atlas area
        cs = json.dumps(f.get("geometry", {}).get("coordinates", []))
        pts = [(float(a), float(b)) for a, b in re.findall(r"\[(-?\d+\.?\d*), (-?\d+\.?\d*)\]", cs)]
        if any(-81 <= x <= -59 and 37.5 <= y <= 52.5 for x, y in pts): keep.append(f)
    os.makedirs(os.path.join(RAW, "nativeland"), exist_ok=True)
    json.dump({"source": "https://native-land.ca", "fetched": time.strftime("%Y-%m-%d"), "type": "FeatureCollection", "features": keep},
              open(os.path.join(RAW, "nativeland", "territories.json"), "w"))
    print("Native Land territories in the atlas area:", len(keep), "in all")

if __name__ == "__main__":
    for a in sys.argv[1:] or ["mindat", "nativeland"]: {"mindat": mindat, "nativeland": nativeland}[a]()
