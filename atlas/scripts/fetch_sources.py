"""Download the non-OpenStreetMap sources the atlas uses: EPA SDWIS water systems (6 states),
NJDEP Known Contaminated Sites, Army Corps FUDS points, Census ZIP centroids. Writes into raw/."""
import json, os, subprocess, zipfile
os.makedirs("raw/sdwis", exist_ok=True); os.makedirs("raw/haz", exist_ok=True); os.makedirs("raw/zcta", exist_ok=True)
def get(url, fn, t=300):
    subprocess.run(["curl", "-s", "-L", "-m", str(t), "--retry", "3", url, "-o", fn], check=False)
    return os.path.getsize(fn) if os.path.exists(fn) else 0
EF = "https://data.epa.gov/efservice/WATER_SYSTEM/PRIMACY_AGENCY_CODE/{st}/PWS_TYPE_CODE/TNCWS/PWS_ACTIVITY_CODE/{a}/CSV"
for st in ("NJ", "NY", "PA", "DE", "MD", "CT"):
    print(st, get(EF.format(st=st, a="A"), f"raw/sdwis/{st}_TNCWS.csv"), get(EF.format(st=st, a="I"), f"raw/sdwis/{st}_TNCWS_inactive.csv"))
base = "https://mapsdep.nj.gov/arcgis/rest/services/Features/Environmental_NJEMS/MapServer/0/query"
off, feats = 0, []
while True:
    r = subprocess.run(["curl", "-s", "-m", "120", base + f"?where=1%3D1&outFields=*&outSR=4326&f=json&resultOffset={off}&resultRecordCount=2000"], capture_output=True, text=True)
    d = json.loads(r.stdout); fs = d.get("features", []); feats += fs; off += len(fs)
    if not fs or not d.get("exceededTransferLimit"): break
json.dump(feats, open("raw/haz/nj_kcsl.json", "w")); print("KCSL", len(feats))
print("FUDS", get("https://geospatial-usace.opendata.arcgis.com/api/download/v1/items/3f8354667d5b4b1b8ad7a6e00c3cf3b1/csv?layers=1", "raw/haz/fuds_points.csv"))
get("https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip", "raw/zcta/z.zip")
zipfile.ZipFile("raw/zcta/z.zip").extractall("raw/zcta"); print("ZCTA ok")
