"""Give unnamed OpenStreetMap places a findable name. OpenStreetMap often records an abandoned building, ruin or
vacant storefront without a name. For each one this looks for the nearest named place in Overture Maps (any status)
within 30 m, then the nearest town or hamlet within 8 km, and names the record "Near <that place>". The card says
where the name came from, since the nearest listing can be a neighbor or the current occupant.

usage: python name_unnamed.py <sites.json> [<sites.json> ...]   (needs ne/raw/places_all.parquet, ne/raw/rate_div.parquet)"""
import json, math, re, sys
import duckdb
import numpy as np
from scipy.spatial import cKDTree
K = math.cos(math.radians(41.5))
def xy(lat, lon): return np.column_stack([np.asarray(lon) * 111.32 * K, np.asarray(lat) * 110.57])
con = duckdb.connect()
P = con.execute("SELECT name, cat, st, lat, lon FROM 'ne/raw/places_all.parquet' WHERE name IS NOT NULL").fetchall()
PT = cKDTree(xy([p[3] for p in P], [p[4] for p in P]))
D = con.execute("SELECT name, lat, lon FROM 'ne/raw/rate_div.parquet' WHERE subtype IN ('locality','neighborhood','macrohood','borough') AND name IS NOT NULL").fetchall()
DT = cKDTree(xy([d[1] for d in D], [d[2] for d in D]))
OSM = re.compile(r"^[nwr]\d+$|^neOpe")
for fn in sys.argv[1:]:
    d = json.load(open(fn)); S = d["sites"]
    idx = [i for i, s in enumerate(S) if not s.get("n") and (OSM.match(s["i"]) or s["i"].startswith("neOpe"))]
    if not idx: print(fn, "nothing to name"); continue
    q = xy([S[i]["a"] for i in idx], [S[i]["o"] for i in idx])
    dp, ip = PT.query(q); dd, id_ = DT.query(q)
    n1 = n2 = 0
    for j, i in enumerate(idx):
        s = S[i]; x = s.setdefault("x", {})
        if dp[j] <= 0.03:
            nm, cat, st = P[ip[j]][0], P[ip[j]][1], P[ip[j]][2]
            s["n"] = "Near " + nm
            x["Name"] = (f"OpenStreetMap gives no name. The nearest listed place in Overture Maps is {nm}"
                         + (f" ({cat.replace('_', ' ')}" + (", listed as closed" if st and st != "open" else "") + ")" if cat else "")
                         + f", {round(dp[j] * 1000)} m away. It may be a neighbor or the current occupant.")
            n1 += 1
        elif dd[j] <= 8:
            s["n"] = "Near " + D[id_[j]][0]
            x["Name"] = f"OpenStreetMap gives no name. The nearest town or neighborhood is {D[id_[j]][0]}, {dd[j]:.1f} km away."
            n2 += 1
    json.dump(d, open(fn, "w"), separators=(",", ":"), ensure_ascii=False)
    print(fn, len(idx), "unnamed;", n1, "named from a nearby listing,", n2, "from the nearest town")
