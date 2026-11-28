"""New Jersey WARN Act notices, 2021 to date (NJ Department of Labor yearly archive PDFs). A WARN notice is filed
60 to 90 days before a closing or mass layoff of 50 or more workers, so it is an early, official record of buildings
being shut. Each notice gives the company, town, date and number of workers, not an address: the company is matched
to a named place in Overture Maps within 8 km of the town center. Unmatched notices are left out.
Writes raw/warn/nj_warn.json."""
import glob, json, math, re
import duckdb, pdfplumber
import numpy as np
from scipy.spatial import cKDTree
rows = []
for fn in sorted(glob.glob("raw/warn/nj_20*.pdf")):
    yr = fn[-8:-4]
    with pdfplumber.open(fn) as pdf:
        for pg in pdf.pages:
            for t in pg.extract_tables():
                for r in t:
                    r = [(c or "").replace("\n", " ").strip() for c in r]
                    if len(r) < 5 or not r[0] or r[0].startswith("Company") or not re.search(r"\d", r[4] or ""): continue
                    rows.append({"company": r[0], "city": r[1], "posted": f"{r[2]} {yr}", "effective": r[3], "workers": re.sub(r"\D", "", r[4])[:6], "year": yr})
print("notices", len(rows))
con = duckdb.connect()
D = con.execute("SELECT lower(name), lat, lon FROM 'ne/raw/rate_div.parquet' WHERE subtype='locality'").fetchall()
town = {}
for n, a, o in D:
    if 39 < a < 41.5 and -75.6 < o < -73.8: town.setdefault(n, (a, o))
P = con.execute("SELECT name, cat, st, lat, lon FROM 'ne/raw/places_all.parquet' WHERE lat BETWEEN 38.8 AND 41.5 AND lon BETWEEN -75.7 AND -73.8").fetchall()
K = math.cos(math.radians(40.3))
T = cKDTree(np.column_stack([[p[4] * 111.32 * K for p in P], [p[3] * 110.57 for p in P]]))
STOP = {"inc", "llc", "corp", "corporation", "company", "co", "the", "of", "and", "us", "usa", "group", "holdings", "lp", "ltd", "services", "nj", "new", "jersey"}
def toks(s): return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 1]
out = []; miss = 0
for r in rows:
    city = re.sub(r"\(.*?\)|,.*", "", r["city"]).strip().lower()
    m = re.search(r"work location:\s*([^)]+)", r["city"], re.I)
    if m: city = re.sub(r",.*", "", m.group(1)).strip().lower()
    c = town.get(city) or town.get(city.replace(" township", "")) or town.get(city + " township")
    ct = [w for w in toks(r["company"]) if w not in set(toks(city))]
    if not c or not ct: miss += 1; continue
    best = None
    for j in T.query_ball_point((c[1] * 111.32 * K, c[0] * 110.57), 8):
        pt = set(toks(P[j][0]))
        if ct[0] in pt and (len(ct) == 1 or len(set(ct[:3]) & pt) >= min(2, len(ct))):
            d = math.hypot((P[j][4] - c[1]) * 111.32 * K, (P[j][3] - c[0]) * 110.57)
            if best is None or d < best[0]: best = (d, j)
    if not best: miss += 1; continue
    p = P[best[1]]
    out.append({**r, "lat": p[3], "lon": p[4], "place": p[0], "cat": p[1], "status": p[2]})
json.dump(out, open("raw/warn/nj_warn.json", "w"), indent=0)
print("matched to a place", len(out), "| not matched", miss)
for o in out[:8]: print(o["company"], "|", o["city"], "->", o["place"], o["status"], o["effective"])
