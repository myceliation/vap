"""Place VAP records that have no position by matching their street address to a parcel's PROP_LOC in the same municipality (NJGIN parcels)."""
import csv, json, re, subprocess, os
SVC = "https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services/Parcels_Composite_NJ_WM/FeatureServer/0/query"
rows = [r for r in csv.DictReader(open(os.environ.get("VAP_CSV", "../data/properties.csv"))) if not r["lat"]]
cache = json.load(open("raw/vapparcel/addr.json")) if os.path.exists("raw/vapparcel/addr.json") else {}
ABBR = {"ROAD": "RD", "AVENUE": "AVE", "STREET": "ST", "DRIVE": "DR", "PLACE": "PL", "LANE": "LN", "COURT": "CT", "BOULEVARD": "BLVD", "HIGHWAY": "HWY", "ROUTE": "RT"}
def clean(a):
    a = re.sub(r"\b(STE|SUITE|UNIT|APT|#)\s*\S+", "", a.upper()).replace(".", "").strip(" ,")
    return re.sub(r"\s+", " ", a)
done = 0
for r in rows:
    a = clean(r["address"] or "")
    m = re.match(r"(\d+)\s+(.+)", a)
    if not m: continue
    key = f"{r['muni_code']}|{a}"
    if key in cache: continue
    num, street = m.group(1), m.group(2).split(",")[0]
    word = max(street.split(), key=len).replace("'", "")
    where = f"PCL_MUN='{r['muni_code']}' AND (PROP_LOC LIKE '{num} %{word}%' OR PROP_LOC LIKE '{num} %{ABBR.get(word, word)}%')"
    res = subprocess.run(["curl", "-s", "-m", "40", "-G", SVC, "--data-urlencode", "where=" + where, "-d", "outFields=PAMS_PIN,PROP_LOC,PROP_CLASS,BLDG_DESC,YR_CONSTR,IMPRVT_VAL,CALC_ACRE,PROP_USE,FAC_NAME",
                          "-d", "returnCentroid=true", "-d", "returnGeometry=false", "-d", "outSR=4326", "-d", "f=json"], capture_output=True, text=True)
    try: f = json.loads(res.stdout)["features"]
    except Exception: continue
    cache[key] = [{**x["attributes"], "lat": x["centroid"]["y"], "lon": x["centroid"]["x"]} for x in f[:3]] if f else []
    done += 1
json.dump(cache, open("raw/vapparcel/addr.json", "w")); print("queried", done, "| matched", sum(1 for v in cache.values() if v), "of", len(cache))
