#!/usr/bin/env python3
"""Adds rows from raw/extra2/*.json (and raw/mindat/localities.json) to built site files, and a "Traditional territory"
line from raw/nativeland/territories.json. Places closer than DUP metres to an existing place are not added again;
the existing place gets an "Also recorded as" line instead.
  python scripts/patch_extra.py site/data/sites.json ne/*/site/data/sites.json      (then rate.py / ne_rate.py, split_data.py)"""
import json, math, os, pickle, sys
from scipy.spatial import cKDTree
from shapely.geometry import Point, shape
from shapely.strtree import STRtree
REGION = pickle.load(open("raw/region.pkl", "rb")); RT = STRtree([c["poly"] for c in REGION])
def core_county(lat, lon):
    pt = Point(lon, lat)
    for i in RT.query(pt):
        if REGION[i]["poly"].contains(pt): return int(i)
    return None
K = math.cos(math.radians(41.5)); xy = lambda a, o: (o * 111.32 * K, a * 110.57)
SRC = []
for f in sorted(os.listdir("raw/extra2")): SRC += json.load(open("raw/extra2/" + f))["rows"]
if os.path.exists("raw/mindat/localities.json"):
    for r in json.load(open("raw/mindat/localities.json"))["rows"]:
        SRC.append({"id": f"mindat{r['id']}", "lat": r["lat"], "lon": r["lon"], "cat": "mine", "state": "documented", "cond": "Condition not verified",
                    "label": "Mine, quarry or prospect (Mindat)", "name": r["name"],
                    "x": {"Record": "Mindat.org mineral locality" + (f"; minerals and elements: {r['elements'][:120]}" if r.get("elements") else "")
                          + (f". {r['about'][:200]}" if r.get("about") else ""),
                          "Note": "Mindat does not record whether a working is active. Most old Northeast mines and prospects are long closed; quarries are often still worked."},
                    "src": f"https://www.mindat.org/loc-{r['id']}.html"})
DUP = {"transport": 0.06, "mine": 0.15, "military": 0.15, "lost": 0.3, "water": 0.2}
TER = []
if os.path.exists("raw/nativeland/territories.json"):
    for f in json.load(open("raw/nativeland/territories.json"))["features"]:
        try: TER.append((shape(f["geometry"]).buffer(0), f["properties"]["Name"].strip()))
        except Exception: pass
TT = STRtree([g for g, _ in TER]) if TER else None
def territory(lat, lon):
    pt = Point(lon, lat); out = []
    for i in TT.query(pt):
        g, n = TER[i]
        if g.contains(pt) and n not in out: out.append(n)
    return out
FILES = {p: json.load(open(p)) for p in sys.argv[1:]}
TREES = {p: cKDTree([xy(t["a"], t["o"]) for t in d["sites"]]) for p, d in FILES.items()}
home = {}                                   # each new row goes to exactly one file: the core if it is in a core county, else the nearest region
for r in SRC:
    if core_county(r["lat"], r["lon"]) is not None:
        home[r["id"]] = next((p for p in FILES if p.startswith("site/")), None); continue
    best = min(((TREES[p].query(xy(r["lat"], r["lon"]))[0], p) for p in FILES if not p.startswith("site/")), default=(99, None))
    home[r["id"]] = best[1] if best[0] < 8 else None
for p, d in FILES.items():
    m = d["meta"]; S = d["sites"]; core = p.startswith("site/")
    CI = {c[0]: i for i, c in enumerate(m["cats"])}; SI = {k: i for i, k in enumerate(m["states"])}; CD = {c: i for i, c in enumerate(m["cond"])}
    tree = TREES[p]; ids = {t["i"] for t in S}; added = noted = 0
    for r in SRC:
        if r["id"] in ids or home.get(r["id"]) != p: continue
        dist, j = tree.query(xy(r["lat"], r["lon"]))
        if dist < DUP.get(r["cat"], 0.05):
            S[j].setdefault("x", {})["Also recorded as"] = f"{r['label']}: {r['name']} ({r['x']['Record'][:160]})"; noted += 1; continue
        ck = core_county(r["lat"], r["lon"]) if core else S[j]["k"]
        S.append({"i": r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[r["cat"]], "s": SI[r["state"]], "cd": CD[r["cond"]], "lp": 0,
                  "k": ck, "l": r["label"], "n": r["name"], "x": dict(r["x"]), "src": r["src"]}); added += 1; ids.add(r["id"])
    nt = 0
    if TT is not None:
        for t in S:
            ter = territory(t["a"], t["o"])
            if ter: t.setdefault("x", {})["Traditional territory"] = ", ".join(ter[:4]) + " (Native Land Digital map; not a legal boundary)"; nt += 1
    json.dump(d, open(p, "w"), separators=(",", ":"), ensure_ascii=False)
    print(p, "| added:", added, "| noted on existing places:", noted, "| territory lines:", nt)
