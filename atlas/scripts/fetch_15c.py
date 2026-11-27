"""NJ public parcels that carry a building (MOD-IV class 15C, improvement value above zero), from the NJGIN statewide
parcel composite. Writes raw/c15/c15.json: one row per parcel with centroid, town, block/lot, values, facility name."""
import json, os, time, urllib.parse, urllib.request
SVC = "https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services/Parcels_Composite_NJ_WM/FeatureServer/0/query"
F = "PAMS_PIN,MUN_NAME,COUNTY,PCLBLOCK,PCLLOT,PROP_CLASS,PROP_LOC,OWNER_NAME,LAND_VAL,IMPRVT_VAL,CALC_ACRE,FAC_NAME,PROP_USE,BLDG_DESC,BLDG_CLASS,YR_CONSTR,DEED_DATE"
os.makedirs("raw/c15", exist_ok=True); out = []; off = 0
while True:
    q = urllib.parse.urlencode({"where": "PROP_CLASS='15C' AND IMPRVT_VAL>0", "outFields": F, "returnGeometry": "false", "returnCentroid": "true",
                                "outSR": "4326", "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 2000, "f": "json"})
    for k in range(4):
        try: d = json.loads(urllib.request.urlopen(SVC + "?" + q, timeout=120).read()); break
        except Exception as e: time.sleep(5 * (k + 1))
    fs = d.get("features", [])
    for f in fs:
        a = f["attributes"]; c = f.get("centroid") or {}
        if c.get("y") is None: continue
        a["lat"] = round(c["y"], 6); a["lon"] = round(c["x"], 6); out.append(a)
    off += len(fs)
    if not fs or not d.get("exceededTransferLimit"): break
json.dump(out, open("raw/c15/c15.json", "w"))
print("class 15C parcels with buildings:", len(out))
