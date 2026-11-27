"""NJDEP land use change: developed land (residential, commercial, industrial, utility, mixed, other urban, recreation) in the earlier year
that became natural cover (4000s forest/brush/old field, 6000s wetland) in the later year: demolished or abandoned homesteads, works and grounds."""
import json, subprocess
from shapely.geometry import shape
SVC = "https://mapsdep.nj.gov/arcgis/rest/services/Features/Land_lu/MapServer/{}/query"
LAYERS = [(11, "LU95", "LU02", "LABEL02", "LABEL95", "1995", "2002"), (7, "LU02", "LU07", "LABEL07", "LABEL02", "2002", "2007"), (0, "LU07", "LU12", "LABEL12", "LABEL07", "2007", "2012")]
out = []
for lid, old, new, lab, olab, y0, y1 in LAYERS:
    where = (f"(({old}>=1100 AND {old}<1460) OR ({old}>=1499 AND {old}<1710) OR ({old}>=1800 AND {old}<1900)) "
             f"AND (({new}>=4000 AND {new}<5000) OR ({new}>=6000 AND {new}<7000))")
    off = 0
    while True:
        r = subprocess.run(["curl", "-s", "-m", "150", "-G", SVC.format(lid), "--data-urlencode", "where=" + where, "-d", f"outFields=ACRES,{old},{new},{lab},{olab}",
                            "-d", "returnGeometry=true", "-d", "outSR=4326", "-d", "geometryPrecision=5", "-d", f"resultOffset={off}", "-d", "resultRecordCount=1000", "-d", "f=geojson"],
                           capture_output=True, text=True)
        try: fs = json.loads(r.stdout)["features"]
        except Exception: print("fail", lid, off, r.stdout[:200]); break
        for f in fs:
            try: c = shape(f["geometry"]).representative_point()
            except Exception: continue
            p = f["properties"]
            out.append({"lat": round(c.y, 5), "lon": round(c.x, 5), "acres": round(p.get("ACRES") or 0, 2), "from": y0, "to": y1,
                        "was": p.get(olab), "now": p.get(lab), "was_code": p.get(old), "code": p.get(new)})
        print(lid, off, len(fs), flush=True)
        if len(fs) < 1000: break
        off += 1000
json.dump(out, open("raw/orchard/nj_devchange.json", "w")); print("polygons", len(out))
