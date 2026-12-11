"""New York public parcels that carry a building: the New York match for New Jersey's class 15C layer (fetch_15c.py).

Source: NYS Tax Parcels Public (NYS GIS Program Office, free, no key), about 3.8 million parcels from the 38 counties
that share owner data, including New York City. A parcel is kept when
  - the owner is public: OWNER_TYPE 1 federal, 2 state, 3 county, 4 city, 5 town, 6 village, 7 other municipal,
    9 school district (8 = private owners: never fetched, so no private names are stored), and
  - the total assessed value is above the land value (so there is a building or other improvement), and
  - the property class is one where an empty building is plausible: 1xx farm, 2xx house, 3xx vacant land,
    4xx commercial, 5xx recreation (camps, resorts, clubs), 7xx industrial, 9xx forest and park land.
    Classes 6xx (schools, offices, firehouses in use) and 8xx (utilities) are left out.
Mailing addresses are not fetched. Writes raw/nypub/nypub.json: one row per parcel with its centroid.
Run from atlas_work (same as the other fetch scripts):  python scripts/fetch_ny_public.py
"""
import json, os, time, urllib.parse, urllib.request

SVC = "https://services6.arcgis.com/EbVsqZ18sv1kVJ3k/arcgis/rest/services/NYS_Tax_Parcels_Public/FeatureServer/1/query"
F = ("OBJECTID,COUNTY_NAME,MUNI_NAME,CITYTOWN_NAME,PARCEL_ADDR,PRINT_KEY,SWIS_SBL_ID,PROP_CLASS,ROLL_SECTION,OWNER_TYPE,"
     "PRIMARY_OWNER,NYS_NAME,LAND_AV,TOTAL_AV,FULL_MARKET_VAL,YR_BLT,SQFT_LIVING,GFA,BLDG_STYLE_DESC,USED_AS_DESC,"
     "CALC_ACRES,ROLL_YR")
CLASSES = "1234579"
OUT = "raw/nypub"; os.makedirs(OUT, exist_ok=True)
PART = os.path.join(OUT, "parts"); os.makedirs(PART, exist_ok=True)


def get(params):
    q = urllib.parse.urlencode({**params, "f": "json"})
    for k in range(5):
        try:
            d = json.loads(urllib.request.urlopen(SVC + "?" + q, timeout=180).read())
            if "error" not in d: return d
        except Exception:
            pass
        time.sleep(10 * (k + 1))
    raise RuntimeError("query failed: " + params.get("where", ""))


STEP = 100000  # OBJECTID ranges: the only filter the service answers quickly (owner type, class and county alone time out)


def keep(a):  # class and building value are filtered here, not in the query
    pc = str(a.get("PROP_CLASS") or "")
    return pc[:1] in CLASSES and (a.get("TOTAL_AV") or 0) > (a.get("LAND_AV") or 0)


def fetch(lo):
    fn = os.path.join(PART, f"{lo}.json")
    if os.path.exists(fn): return json.load(open(fn))
    where = f"OBJECTID>={lo} AND OBJECTID<{lo + STEP} AND OWNER_TYPE IN ('1','2','3','4','5','6','7','9')"
    rows, off = [], 0
    while True:
        d = get({"where": where, "outFields": F, "returnGeometry": "false", "returnCentroid": "true", "outSR": "4326",
                 "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000})
        fs = d.get("features", [])
        for f in fs:
            a = f["attributes"]; c = f.get("centroid") or {}
            if c.get("y") is None or not keep(a): continue
            a["lat"] = round(c["y"], 6); a["lon"] = round(c["x"], 6); rows.append(a)
        off += len(fs)
        if not fs or not d.get("exceededTransferLimit"): break
        time.sleep(0.3)
    json.dump(rows, open(fn, "w"))
    return rows


top = get({"where": "1=1", "outStatistics": json.dumps([{"statisticType": "max", "onStatisticField": "OBJECTID", "outStatisticFieldName": "m"}])})
top = top["features"][0]["attributes"]["m"]
out = []
for lo in range(1, top + 1, STEP):
    r = fetch(lo); out += r
    print(f"ids {lo}-{lo + STEP - 1}: {len(r)}", flush=True)
json.dump(out, open(os.path.join(OUT, "nypub.json"), "w"))
print("NY public parcels with buildings:", len(out))
