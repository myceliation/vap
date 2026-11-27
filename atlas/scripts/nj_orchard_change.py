"""NJDEP land use change layers: polygons coded 2200 (orchards, vineyards, nurseries, horticultural areas) in the earlier year that
became natural cover (4000s forest/brush/old field, 6000s wetland) in the later year. These are places likely to hold unmanaged orchard trees."""
import json, subprocess
from shapely.geometry import shape
SVC = "https://mapsdep.nj.gov/arcgis/rest/services/Features/Land_lu/MapServer/{}/query"
LAYERS = [(11, "LU95", "LU02", "LABEL02", "1995", "2002"), (7, "LU02", "LU07", "LABEL07", "2002", "2007"), (0, "LU07", "LU12", "LABEL12", "2007", "2012")]
out = []
for lid, old, new, lab, y0, y1 in LAYERS:
    where = f"{old}=2200 AND (({new}>=4000 AND {new}<5000) OR ({new}>=6000 AND {new}<7000))"
    off = 0
    while True:
        r = subprocess.run(["curl", "-s", "-m", "120", "-G", SVC.format(lid), "--data-urlencode", "where=" + where, "-d", f"outFields=ACRES,{new},{lab}",
                            "-d", "returnGeometry=true", "-d", "outSR=4326", "-d", "geometryPrecision=5", "-d", f"resultOffset={off}", "-d", "resultRecordCount=1000", "-d", "f=geojson"],
                           capture_output=True, text=True)
        try: fs = json.loads(r.stdout)["features"]
        except Exception: print("fail", lid, off, r.stdout[:150]); break
        for f in fs:
            try: g = shape(f["geometry"]); c = g.representative_point()
            except Exception: continue
            p = f["properties"]
            out.append({"lat": round(c.y, 5), "lon": round(c.x, 5), "acres": round(p.get("ACRES") or 0, 2), "from": y0, "to": y1, "now": p.get(lab), "code": p.get(new)})
        print(lid, off, len(fs), flush=True)
        if len(fs) < 1000: break
        off += 1000
json.dump(out, open("raw/orchard/nj_change.json", "w")); print("polygons", len(out))
