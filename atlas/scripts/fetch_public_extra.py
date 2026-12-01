#!/usr/bin/env python3
"""Public federal lists of former and closed places, no keys needed.  -> raw/extra2/*.json (rows for patch_extra.py / add_status.py)

  gnis_hist.json   USGS Geographic Names "(historical)" features: former settlements, forts and batteries, drained
                   reservoirs, canals, ferries and fords. GNIS marks a name "(historical)" when the feature no longer exists
                   or no longer has that use. Positions are as GNIS recorded them, often from old topographic maps.
  nbi_closed.json  Federal Highway Administration National Bridge Inventory 2024: bridges coded "K", closed to all traffic.
"""
import csv, io, json, os, urllib.request, zipfile
os.makedirs("raw/extra2", exist_ok=True)
UA = {"User-Agent": "decay-atlas/1.0"}
def fetch(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=600).read()
NE = {"New Jersey", "New York", "Pennsylvania", "Delaware", "Maryland", "Connecticut", "Rhode Island", "Massachusetts",
      "Vermont", "New Hampshire", "Maine", "District of Columbia"}
G = {"Populated Place": ("lost", "documented", "Former settlement (historical name)"), "Military": ("military", "documented", "Former fort, battery or military site"),
     "Reservoir": ("water", "documented", "Former reservoir"), "Canal": ("transport", "documented", "Former canal"),
     "Crossing": ("transport", "documented", "Former ferry, ford or crossing"), "Mine": ("mine", "documented", "Former mine")}
rows = []
for f in ("HistoricalFeatures", "PopulatedPlaces"):
    z = zipfile.ZipFile(io.BytesIO(fetch(f"https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/Topical/{f}_National_Text.zip")))
    name = next(n for n in z.namelist() if n.endswith(".txt"))
    for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig"), delimiter="|"):
        if r["state_name"] not in NE or "(historical)" not in r["feature_name"] or r["feature_class"] not in G: continue
        lat, lon = float(r["prim_lat_dec"] or 0), float(r["prim_long_dec"] or 0)
        if not lat: continue
        cat, st, lab = G[r["feature_class"]]
        rows.append({"id": "gnis" + r["feature_id"], "lat": lat, "lon": lon, "cat": cat, "state": st, "cond": "Condition not verified", "label": lab,
                     "name": r["feature_name"].replace(" (historical)", ""),
                     "x": {"Record": f"USGS Geographic Names Information System feature {r['feature_id']}, class {r['feature_class']}, marked historical"
                           + (f"; on the {r['map_name']} topographic map" if r.get("map_name") else "") + ". The feature no longer exists or no longer has this use; the position may be approximate."},
                     "src": f"https://edits.nationalmap.gov/apps/gaz-domestic/public/summary/{r['feature_id']}"})
uniq = {r["id"]: r for r in rows}
json.dump({"source": "USGS GNIS", "rows": list(uniq.values())}, open("raw/extra2/gnis_hist.json", "w"))
print("GNIS historical:", len(uniq))

def dms(v, w):
    v = v.strip().strip("'").zfill(w)
    if not v.strip("0"): return None
    d = int(v[:w - 6]); m = int(v[w - 6:w - 4]); s = int(v[w - 4:]) / 100
    return d + m / 60 + s / 3600
KIND = {"1": "concrete", "2": "continuous concrete", "3": "steel", "4": "continuous steel", "5": "prestressed concrete", "6": "continuous prestressed concrete",
        "7": "wood or timber", "8": "masonry", "9": "aluminum, wrought iron or cast iron", "0": "other"}
b = []
for st in ["NJ", "NY", "PA", "DE", "MD", "DC", "CT", "RI", "MA", "VT", "NH", "ME"]:
    for r in csv.DictReader(io.StringIO(fetch(f"https://www.fhwa.dot.gov/bridge/nbi/2024/delimited/{st}24.txt").decode("latin-1"))):
        if r["OPEN_CLOSED_POSTED_041"].strip("'") != "K": continue
        lat, lon = dms(r["LAT_016"], 8), dms(r["LONG_017"], 9)
        if not lat or not lon: continue
        car = r["FACILITY_CARRIED_007"].strip("' "); over = r["FEATURES_DESC_006A"].strip("' ")
        yb = r["YEAR_BUILT_027"].strip("'"); yr = r["YEAR_RECONSTRUCTED_106"].strip("'")
        b.append({"id": f"nbi{st}{r['STRUCTURE_NUMBER_008'].strip(chr(39)+' ')}", "lat": lat, "lon": -lon, "cat": "transport", "state": "disused", "cond": "Condition not verified",
                  "label": "Bridge closed to all traffic", "name": (car.title() + " over " + over.title()) if car and over else (car or over).title() or "Closed bridge",
                  "x": {"Record": "National Bridge Inventory 2024: closed to all traffic (item 41 code K)" + (f"; built {yb}" if yb and yb != "0000" else "")
                        + (f", rebuilt {yr}" if yr and yr != "0000" else "") + f"; main span {KIND.get(r['STRUCTURE_KIND_043A'].strip(chr(39)), 'other')}",
                        "Note": "Closed bridges are often still standing and still owned and inspected. Closed to traffic does not mean open to people on foot."},
                  "src": "https://www.fhwa.dot.gov/bridge/nbi/ascii.cfm"})
json.dump({"source": "FHWA National Bridge Inventory 2024", "rows": b}, open("raw/extra2/nbi_closed.json", "w"))
print("NBI closed bridges:", len(b))
