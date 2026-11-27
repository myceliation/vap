"""Street-level layer: Overture transportation segments (roads and trails, from OpenStreetMap) for the map region,
simplified (~2 m) and split into 0.25-degree tiles for loading at street zoom. Classes kept: through roads, local streets, tracks, paths."""
import duckdb, pickle, json, os, math
from shapely import wkb
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
KEEP = ["motorway", "trunk", "primary", "secondary", "tertiary", "residential", "unclassified", "living_street", "track", "path", "bridleway"]
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2';")
rows = con.execute(f"""SELECT class, names.primary, ST_AsWKB(geometry) FROM read_parquet('s3://overturemaps-us-west-2/release/2026-11-18.0/theme=transportation/type=segment/*', hive_partitioning=1)
  WHERE subtype='road' AND class IN ({','.join("'" + k + "'" for k in KEEP)}) AND bbox.xmin BETWEEN {x0} AND {x1} AND bbox.ymin BETWEEN {y0} AND {y1}""").fetchall()
print("segments", len(rows), flush=True)
CI = {k: i for i, k in enumerate(KEEP)}; tiles = {}
for cls, nm, g in rows:
    try: geom = wkb.loads(bytes(g)).simplify(0.00002)
    except Exception: continue
    cs = list(geom.coords)
    if len(cs) < 2: continue
    tx, ty = math.floor(cs[0][0] * 4) / 4, math.floor(cs[0][1] * 4) / 4
    t = tiles.setdefault((ty, tx), {"n": [], "ni": {}, "s": []})
    ni = -1
    if nm:
        if nm not in t["ni"]: t["ni"][nm] = len(t["n"]); t["n"].append(nm)
        ni = t["ni"][nm]
    flat = []; px = py = 0
    for x, y in cs:
        ix, iy = round(x * 1e5), round(y * 1e5); flat += [ix - px, iy - py]; px, py = ix, iy
    t["s"].append([CI[cls], ni, flat])
os.makedirs("site/data/st", exist_ok=True)
import gzip; tot = 0; idx = []
for (ty, tx), t in tiles.items():
    js = lambda v: str(int(v)) if v == int(v) else str(v)  # file names as the page writes them: 40_-74, 40.25_-74.5
    fn = f"site/data/st/{js(ty)}_{js(tx)}.json"; b = json.dumps({"n": t["n"], "s": t["s"]}, separators=(",", ":"), ensure_ascii=False).encode()
    open(fn, "wb").write(b); tot += len(gzip.compress(b, 6)); idx.append([ty, tx])
json.dump({"classes": KEEP, "tiles": idx, "size": 0.25}, open("site/data/st/index.json", "w"))
print("tiles", len(tiles), "total gzipped MB", round(tot / 1e6, 1))
