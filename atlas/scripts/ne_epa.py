"""EPA Superfund NPL sites and EPA-funded brownfield (ACRES) properties for the Northeast states. Writes ne/raw/npl.json, acres.json."""
import json, time, urllib.parse, urllib.request
ORG = "https://services.arcgis.com/cJ9YHowT8TU7DUyn/arcgis/rest/services/"
ST = ["MD", "DE", "DC", "PA", "NY", "CT", "RI", "MA", "VT", "NH", "ME", "NJ"]
def q(svc, where, fields="*"):
    out, off = [], 0
    while True:
        u = ORG + svc + "/FeatureServer/0/query?" + urllib.parse.urlencode({"where": where, "outFields": fields, "outSR": 4326, "f": "json", "resultOffset": off, "resultRecordCount": 1000})
        for k in range(4):
            try: d = json.loads(urllib.request.urlopen(u, timeout=120).read()); break
            except Exception: time.sleep(5 * (k + 1))
        fs = d.get("features", []); out += fs; off += len(fs)
        if not fs or not d.get("exceededTransferLimit"): return out
sl = ",".join(f"'{s}'" for s in ST)
NAMES = ["Maryland", "Delaware", "District of Columbia", "Pennsylvania", "New York", "Connecticut", "Rhode Island", "Massachusetts", "Vermont", "New Hampshire", "Maine", "New Jersey"]
npl = q("Superfund_National_Priorities_List_(NPL)_Sites_with_Status_Information", "State IN (" + ",".join(f"'{n}'" for n in NAMES) + ")")
json.dump({"features": npl}, open("ne/raw/npl.json", "w")); print("NPL", len(npl))
ac = q("All ACRES Properties 8_30_2021".replace(" ", "%20"), f"LABEL_STATE IN ({sl})")
rows = []
for f in ac:
    a = f["attributes"]; g = f.get("geometry") or {}
    if g.get("y") is None: continue
    rows.append({**{k: a.get(k) for k in ("PROPERTY_ID", "PROPERTY_NAME", "ADDRESS1", "CITY", "COUNTY", "LABEL_STATE")}, "lat": g["y"], "lon": g["x"]})
json.dump(rows, open("ne/raw/acres.json", "w")); print("ACRES", len(rows))
