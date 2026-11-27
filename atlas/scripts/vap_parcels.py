"""Look up every VAP record's tax parcel (muni code + block + lot) in the NJGIN statewide parcel service:
centroid, property class, building description, year built, improvement value, acreage. Owner names are not kept."""
import csv, json, subprocess, os, re
SVC = "https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services/Parcels_Composite_NJ_WM/FeatureServer/0/query"
rows = list(csv.DictReader(open(os.environ.get("VAP_CSV", "../data/properties.csv"))))
def norm(v):
    v = (v or "").strip()
    try: f = float(v); return str(int(f)) if f == int(f) else ("%g" % f)
    except ValueError: return v.upper()
pins = {}
for r in rows:
    if not (r["muni_code"] and r["block"] and r["lot"]): continue
    pin = f"{r['muni_code']}_{norm(r['block'])}_{norm(r['lot'])}" + (f"_{r['qualifier'].strip().upper()}" if r["qualifier"].strip() else "")
    pins[pin] = 1
out = json.load(open("raw/vapparcel/parcels.json")) if os.path.exists("raw/vapparcel/parcels.json") else {}
todo = [p for p in pins if p not in out]; print(len(pins), "pins,", len(todo), "to fetch")
F = "PAMS_PIN,PROP_CLASS,BLDG_DESC,LAND_DESC,YR_CONSTR,IMPRVT_VAL,LAND_VAL,CALC_ACRE,BLDG_CLASS,DWELL,PROP_USE,FAC_NAME,PROP_LOC"
for i in range(0, len(todo), 80):
    chunk = todo[i:i + 80]
    where = "PAMS_PIN IN (" + ",".join("'" + p.replace("'", "") + "'" for p in chunk) + ")"
    r = subprocess.run(["curl", "-s", "-m", "60", "-G", SVC, "--data-urlencode", "where=" + where, "-d", "outFields=" + F,
                        "-d", "returnCentroid=true", "-d", "returnGeometry=false", "-d", "outSR=4326", "-d", "f=json"], capture_output=True, text=True)
    try: feats = json.loads(r.stdout)["features"]
    except Exception: print("fail", i, r.stdout[:120]); continue
    for f in feats:
        a = f["attributes"]; c = f.get("centroid") or {}
        out[a["PAMS_PIN"]] = {**{k: v for k, v in a.items() if k != "PAMS_PIN"}, "lat": c.get("y"), "lon": c.get("x")}
    for p in chunk: out.setdefault(p, None)
json.dump(out, open("raw/vapparcel/parcels.json", "w")); print("found", sum(1 for v in out.values() if v), "of", len(out))
