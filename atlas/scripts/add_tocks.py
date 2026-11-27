"""Tocks Island takings. In 1965-1978 the Army Corps of Engineers bought or condemned about 72,000 acres along the
Delaware for the Tocks Island Dam, which was never built; the land became the Delaware Water Gap National Recreation
Area. Most houses were torn down. This layer is every dwelling symbol on the last USGS topographic map made before the
takings (1944-1965 editions), inside today's park boundary, checked against current building footprints (Overture Maps):
no building within 35 m now means the house is gone and a foundation, cellar hole, well or old plantings may remain.

Input: atlas/inputs/tocks_topo.json, made by topo_buildings.py on the USGS GeoTIFFs. Runs after add_lists.py."""
import json, math, os, pickle
from collections import Counter
from shapely.geometry import Point
from shapely.strtree import STRtree
from scipy.spatial import cKDTree

REGION = pickle.load(open("raw/region.pkl", "rb")); T = STRtree([c["poly"] for c in REGION])
def county(lat, lon):
    p = Point(lon, lat)
    for i in T.query(p):
        if REGION[i]["poly"].contains(p): return int(i)
    return None
K = math.cos(math.radians(41.1))
def xy(lat, lon): return (lon * 111.32 * K, lat * 110.57)

src = next((p for p in ("../atlas/inputs/tocks_topo.json", "atlas/inputs/tocks_topo.json", "raw/walpack/tocks_topo.json") if os.path.exists(p)), None)
d = json.load(open("site/data/sites.json")); meta = d["meta"]; S = d["sites"]
if not src:
    print("tocks: no input"); raise SystemExit
CI = {k: i for i, (k, _) in enumerate(meta["cats"])}
SDOC = meta["states"].index("documented"); CD_GONE = meta["cond"].index("Demolished"); CD_UNV = meta["cond"].index("Condition not verified")
tree = cKDTree([xy(x["a"], x["o"]) for x in S]); n = Counter()
ABOUT = ("The federal government bought or condemned this land in the late 1960s and 1970s for the Tocks Island Dam, "
         "which was never built. The land is now the Delaware Water Gap National Recreation Area (National Park Service).")
for lat, lon, kind, quad, yr, status, dist, area in json.load(open(src)):
    k = county(lat, lon)
    if k is None: n["outside region"] += 1; continue
    near = tree.query_ball_point(xy(lat, lon), 0.06)
    if near:
        j = min(near, key=lambda j: (tree.data[j][0] - xy(lat, lon)[0]) ** 2 + (tree.data[j][1] - xy(lat, lon)[1]) ** 2)
        S[j].setdefault("x", {})["Tocks Island taking"] = f"A {'house' if kind == 'dwelling' else 'building'} stands here on the {yr} USGS {quad} map. {ABOUT}"
        n["matched existing"] += 1; continue
    gone = status == "gone"
    S.append({"i": f"tk{round(lat*1e5)}_{round(lon*1e5)}", "a": round(lat, 5), "o": round(lon, 5),
              "c": CI["lost"] if gone else CI.get("house", CI["building"]), "s": SDOC, "cd": CD_GONE if gone else CD_UNV, "lp": 0, "k": k,
              "n": ("Pre-dam house site" if kind == "dwelling" else "Pre-dam farm building site") if gone else ("Pre-dam house, still standing" if kind == "dwelling" else "Pre-dam farm building, still standing"),
              "l": "Taken for the Tocks Island Dam" + (", building gone" if gone else ""),
              "x": {"Map": f"Shown as a {'dwelling' if kind == 'dwelling' else 'barn or outbuilding'} on the USGS {quad} 1:24,000 map ({yr}).",
                    "Today": ("No building within 35 m in current footprint data. Look for a foundation, cellar hole, well, stone walls, lilacs or old fruit trees."
                              if gone else f"A building of about {area} m² stands within {dist} m. It may be the same house; many are empty and owned by the Park Service."),
                    "History": ABOUT,
                    "Position": "Read from the scanned map symbol; expect 20 to 50 m of error.",
                    "Rules": "Federal park land. Entering closed or posted buildings is prohibited."},
              "src": "https://ngmdb.usgs.gov/topoview/"})
    n["added, gone" if gone else "added, standing"] += 1
print("tocks:", dict(n))
json.dump(d, open("site/data/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
