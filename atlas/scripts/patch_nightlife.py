#!/usr/bin/env python3
"""One-off update of built site files without a full rebuild: adds the nightlife category, moves Overture closed bars,
lounges, clubs and adult venues into it, and adds New York surrendered liquor licenses (raw/liquor/ny_closed.json).
A full build does the same through add_layers.py, add_status.py and ne_regions.py.
  python scripts/patch_nightlife.py site/data/sites.json ne/*/site/data/sites.json   (then rate.py / ne_rate.py)"""
import json, math, re, sys
from scipy.spatial import cKDTree
LAB = re.compile(r"^Closed (bar|lounge|brewery|music venue|dance club|nightlife venue|casino|adult entertainment venue|pub|karaoke|hookah lounge)$")
LQK = {"Cabaret": ("nightlife", "Closed cabaret or nightclub"), "Night Club": ("nightlife", "Closed nightclub"), "Tavern": ("nightlife", "Closed tavern"), "Bottle Club": ("nightlife", "Closed bottle club"),
       "Restaurant Brewer": ("nightlife", "Closed brewpub"), "Restaurant": ("nightlife", "Closed bar or tavern"), "Summer Club": ("institution", "Closed summer club"), "Club": ("institution", "Closed club (liquor license surrendered)"),
       "Catering Establishment": ("business", "Closed catering hall"), "Summer Hotel": ("recreation", "Closed summer hotel"), "Hotel": ("recreation", "Closed hotel bar or hotel"),
       "Golf": ("recreation", "Closed golf club"), "Legitimate theatre": ("recreation", "Closed theatre"), "Bowling": ("amuse", "Closed bowling alley")}
LQ = json.load(open("raw/liquor/ny_closed.json"))["rows"]
import pickle
from shapely.geometry import Point
from shapely.strtree import STRtree
REGION = pickle.load(open("raw/region.pkl", "rb")); RT = STRtree([c["poly"] for c in REGION])
def core_county(lat, lon):
    pt = Point(lon, lat)
    for i in RT.query(pt):
        if REGION[i]["poly"].contains(pt): return int(i)
    return None
K = math.cos(math.radians(41.5)); xy = lambda a, o: (o * 111.32 * K, a * 110.57)
for p in sys.argv[1:]:
    d = json.load(open(p)); m = d["meta"]; S = d["sites"]
    if "nightlife" not in [c[0] for c in m["cats"]]: m["cats"].append(["nightlife", "Bars, nightclubs, strip clubs and adult venues"])
    CI = {c[0]: i for i, c in enumerate(m["cats"])}; SI = {k: i for i, k in enumerate(m["states"])}; CD = {c: i for i, c in enumerate(m["cond"])}
    moved = sum(1 for s in S if s["i"].startswith("ov") and LAB.match(s.get("l", "")) and not s.update(c=CI["nightlife"]))
    tree = cKDTree([xy(s["a"], s["o"]) for s in S]); ids = {s["i"] for s in S}; added = noted = 0
    for r in LQ:
        i = "nysla" + re.sub(r"\W", "", r["id"])
        if i in ids: continue
        dist, j = tree.query(xy(r["lat"], r["lon"]))
        if dist > 4: continue                      # outside this file's area
        core = p.startswith("site/"); ck = core_county(r["lat"], r["lon"])
        if core and ck is None: continue           # core file: only places inside the core counties
        if not core and (ck is not None or m["counties"][S[j]["k"]].get("st") != "NY"): continue   # regions: New York outside the core only
        cat, lab = next((v for k_, v in LQK.items() if r["type"].startswith(k_)), ("nightlife", "Closed bar or club"))
        lic = f"New York {r['type']} license" + (f" first issued {r['first']}" if r["first"] else "") + f", surrendered (listed inactive; expiry date {r['expired']})"
        if dist < 0.03:
            S[j].setdefault("x", {})["Also recorded as"] = f"{lab}: {r['name']}, {lic}"; noted += 1; continue
        S.append({"i": i, "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI["disused"], "cd": CD.get("Condition not verified", 0), "lp": 0,
                  "k": ck if core else S[j]["k"], "l": lab, "n": r["name"] or r["addr"],
                  "x": {"License": lic, "Address": f"{r['addr']}, {r['city']}",
                        "Note": "No license is active at this address now. A surrendered license means the licensee gave it up; the building may hold a business under a new name."},
                  "src": "https://data.ny.gov/d/6dg3-2z7i"}); added += 1
    json.dump(d, open(p, "w"), separators=(",", ":"), ensure_ascii=False)
    print(p, "| bars and clubs moved:", moved, "| NY licenses added:", added, "| noted on existing places:", noted)
