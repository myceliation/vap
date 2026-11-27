"""NJDEP layers: demolished historic properties and features, solid waste landfill extents, Brownfield Development Area parcels."""
import json, subprocess
from shapely.geometry import shape
from shapely.ops import transform
import pyproj
B = "https://mapsdep.nj.gov/arcgis/rest/services/Features/"
JOBS = [("hist_props", "Land/MapServer/55", "DEMOLISHED='Yes' OR DEMOLISHED='Y' OR DEMOLISHED='YES'", "NAME,ALT_NAME,ADDRESS,STATUS,NRDATE,SRDATE,POS_BEG,POS_END,NOTES,DEMOLISHED"),
        ("hist_feats", "Land/MapServer/54", "DEMOLISHED='Yes' OR DEMOLISHED='Y' OR DEMOLISHED='YES'", "FEATNAME,FEAT_TYPE,FEATSTATUS,NAME,ADDRESS,STATUS,NOTES,DEMOLISHED"),
        ("landfills", "Utilities/MapServer/29", "1=1", "FACILITY_NAME,ADDRESS,MUNICIPALITY,COUNTY,SITE_AREA"),
        ("bda", "Environmental/MapServer/37", "1=1", "BDA_NAME,BROWNFIELD_NAME,PROP_LOC,MUNICIPALITY,COUNTY,ACRES,OVERALL_SITE_STATUS,OVERALL_SITE_DATE,CONFIRM_CONTAM")]
geod = pyproj.Geod(ellps="WGS84")
for name, path, where, fields in JOBS:
    out = []; off = 0
    while True:
        r = subprocess.run(["curl", "-s", "-m", "150", "-G", B + path + "/query", "--data-urlencode", "where=" + where, "-d", "outFields=" + fields, "-d", "returnGeometry=true",
                            "-d", "outSR=4326", "-d", "geometryPrecision=6", "-d", f"resultOffset={off}", "-d", "resultRecordCount=1000", "-d", "f=geojson"], capture_output=True, text=True)
        try: fs = json.loads(r.stdout)["features"]
        except Exception: print("fail", name, off, r.stdout[:200]); break
        for f in fs:
            try: g = shape(f["geometry"])
            except Exception: continue
            c = g.representative_point() if g.geom_type != "Point" else g
            area = abs(geod.geometry_area_perimeter(g)[0]) if g.geom_type in ("Polygon", "MultiPolygon") else 0
            out.append({"lat": round(c.y, 5), "lon": round(c.x, 5), "m2": round(area), **f["properties"]})
        if len(fs) < 1000: break
        off += len(fs)
    json.dump(out, open(f"raw/njdep/{name}.json", "w")); print(name, len(out), flush=True)
