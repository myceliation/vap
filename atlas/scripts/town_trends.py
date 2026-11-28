"""Shrinking-town measure for every town and township (county subdivision) in the US part of the map.

Data: US Census Bureau API (2000 and 2010 census SF1, 2020 census redistricting file, ACS 2019-2023 five-year
estimates for housing vacancy) and the Census cartographic boundary files for county subdivisions.
For each town: population in 2000 and 2020 and the 2023 estimate (Census bulk files; the Census API now needs a key).
A town counts as shrinking when it lost 10% or more of its people from 2000 to 2020, or 5% or more and is still
losing people after 2020. Towns under 200 people in 2000 are left out. Canada is not covered yet.
Usage: python town_trends.py fetch            -> raw/town_trends.json and raw/cousub/*.zip
       python town_trends.py apply <sites.json> -> adds "Town trend" to each place and the tt field (0 not shrinking, 1 shrinking, 2 unknown)"""
import json, os, sys, time, urllib.request, io, zipfile
UA = {"User-Agent": "decay-atlas/1.0"}
ST = {"NJ": "34", "NY": "36", "PA": "42", "DE": "10", "MD": "24", "DC": "11", "CT": "09", "RI": "44", "MA": "25", "VT": "50", "NH": "33", "ME": "23"}
API = "https://api.census.gov/data/"


def getj(u):
    for i in range(4):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120))
        except Exception as e: print("retry", u[:100], e, flush=True); time.sleep(5 * (i + 1))
    return []


def table(url):
    d = getj(url)
    if not d: return {}
    h = d[0]; ix = {k: i for i, k in enumerate(h)}
    return {r[ix["state"]] + r[ix["county subdivision"]]: r for r in d[1:]}, ix


def fetch():
    """Bulk Census population files (no API key needed): 2000-2010 intercensal and 2020-2023 sub-county estimates."""
    import csv
    os.makedirs("raw/popest", exist_ok=True); os.makedirs("raw/cousub", exist_ok=True)
    F = {"00": "https://www2.census.gov/programs-surveys/popest/datasets/2000-2010/intercensal/cities/sub-est00int.csv",
         "23": "https://www2.census.gov/programs-surveys/popest/datasets/2020-2023/cities/totals/sub-est2023.csv"}
    for k, u in F.items():
        f = "raw/popest/" + u.rsplit("/", 1)[1]
        if not os.path.exists(f): urllib.request.urlretrieve(u, f)
    fps = {v: k for k, v in ST.items()}; T = {}
    for r in csv.DictReader(open("raw/popest/sub-est2023.csv", encoding="latin-1")):
        if r["SUMLEV"] == "050" and r["STATE"] in fps:  # county figures, used where the town is not in the file (cities, Maryland and Delaware)
            T["c" + r["STATE"] + r["COUNTY"]] = {"n": r["NAME"], "st": fps[r["STATE"]], "p20": int(r["ESTIMATESBASE2020"] or 0), "p23": int(r["POPESTIMATE2023"] or 0), "p00": None, "p10": None}
        if r["SUMLEV"] != "061" or r["STATE"] not in fps: continue
        g = r["STATE"] + r["COUNTY"] + r["COUSUB"]
        T[g] = {"n": r["NAME"], "st": fps[r["STATE"]], "p20": int(r["ESTIMATESBASE2020"] or 0), "p23": int(r["POPESTIMATE2023"] or 0), "p00": None, "p10": None}
    by_cs = {}
    for g, t in T.items(): by_cs.setdefault((g[:2], g[5:]), []).append(g)
    for r in csv.DictReader(open("raw/popest/sub-est00int.csv", encoding="latin-1")):
        if r["SUMLEV"] == "050" and r["STATE"] in fps and "c" + r["STATE"] + r["COUNTY"] in T:
            T["c" + r["STATE"] + r["COUNTY"]].update({"p00": int(r["ESTIMATESBASE2000"] or 0) or None, "p10": int(r["CENSUS2010POP"] or 0) or None})
        if r["SUMLEV"] != "061" or r["STATE"] not in fps: continue
        g = r["STATE"] + r["COUNTY"] + r["COUSUB"]
        tgt = [g] if g in T else by_cs.get((r["STATE"], r["COUSUB"]), [])  # Connecticut's county codes changed in 2022
        for x in tgt:
            T[x]["p00"] = int(r["ESTIMATESBASE2000"] or 0) or None; T[x]["p10"] = int(r["CENSUS2010POP"] or 0) or None
    for fp in ST.values():
        z = f"raw/cousub/cb_2023_{fp}_cousub_500k.zip"
        if not os.path.exists(z): urllib.request.urlretrieve(f"https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_{fp}_cousub_500k.zip", z)
    json.dump(T, open("raw/town_trends.json", "w")); print(len(T), "towns;", sum(1 for t in T.values() if t["p00"]), "with 2000 figures")


def apply(path):
    import shapefile
    from shapely.geometry import shape, Point
    from shapely.strtree import STRtree
    T = json.load(open("raw/town_trends.json")); polys, ids = [], []
    for fp in ST.values():
        z = zipfile.ZipFile(f"raw/cousub/cb_2023_{fp}_cousub_500k.zip"); base = f"cb_2023_{fp}_cousub_500k"
        r = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")))
        f = [x[0] for x in r.fields[1:]]; gi = f.index("GEOID")
        for sr in r.iterShapeRecords():
            try: polys.append(shape(sr.shape.__geo_interface__).buffer(0)); ids.append(sr.record[gi])
            except Exception: pass
    tree = STRtree(polys)
    d = json.load(open(path)); S = d["sites"]; n = [0, 0, 0]
    for s in S:
        p = Point(s["o"], s["a"]); g = None
        for i in tree.query(p):
            if polys[i].contains(p): g = ids[i]; break
        t = (T.get(g) or T.get("c" + g[:5])) if g else None
        if not t or not t["p20"]:
            s["tt"] = 2; n[2] += 1; continue
        ch = round(100 * (t["p20"] - t["p00"]) / t["p00"], 1) if t.get("p00") else None
        ch3 = round(100 * (t["p23"] - t["p20"]) / t["p20"], 1) if t.get("p23") else None
        shrink = ch is not None and t["p00"] >= 200 and (ch <= -10 or (ch <= -5 and ch3 is not None and ch3 < 0))
        s["tt"] = 1 if shrink else 0; n[s["tt"]] += 1
        parts = [f"{t['n']}: population {t['p00']:,} in 2000, {t['p20']:,} in 2020 ({ch:+.1f}%)" if ch is not None else f"{t['n']}: population {t['p20']:,} in 2020"]
        if ch3 is not None: parts.append(f"{t['p23']:,} estimated in 2023 ({ch3:+.1f}% since 2020)")
        s.setdefault("x", {})["Town trend"] = "; ".join(parts) + ("; shrinking town" if shrink else "")
    meta = d["meta"]; meta["tt"] = ["Steady or growing town", "Shrinking town", "Town trend unknown"]
    json.dump(d, open(path, "w"), separators=(",", ":"), ensure_ascii=False)
    print(path, "town trend:", dict(zip(meta["tt"], n)))


if __name__ == "__main__":
    if sys.argv[1] == "fetch": fetch()
    else: apply(sys.argv[2])
