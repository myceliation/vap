#!/usr/bin/env python3
"""Places on the map that show each life-cycle stage, for lifecycle.html.  -> site/lifecycle_places.json (and a copy for the page)
  python scripts/lifecycle_places.py site/data/sites.json ne/*/site/data/sites.json
A place counts for a stage when its category, condition, state, label or notes say so (rules below). One place can
fit several stages. Each stage lists a count and up to 14 examples, named ones first, spread across states."""
import json, re, sys, random
from collections import defaultdict
R = [  # (stage, test on (cat, state, cond, text))
 ("buried",      lambda c, s, d, t: c == "lost" or re.search(r"former house site|now (deciduous|mixed|coniferous) forest|historical\) ?$|former settlement", t)),
 ("ruin",        lambda c, s, d, t: s == "ruins" or re.search(r"\b(ruins?|foundation only|cellar hole|chimney (stands|remains))\b", t)),
 ("works",       lambda c, s, d, t: c == "mine" or re.search(r"\b(iron furnace|furnace|kiln|forge|quarry|mill race|gristmill|grist mill|sawmill)\b", t)),
 ("camp",        lambda c, s, d, t: c in ("camp", "youth")),
 ("farm",        lambda c, s, d, t: c in ("farm", "orchard")),
 ("why_policy",  lambda c, s, d, t: c == "military" or re.search(r"state hospital|psychiatric|asylum|sanatorium|developmental center|state school|nike|brewery.*prohibition", t)),
 ("why_merge",   lambda c, s, d, t: re.search(r"closed (public )?school|school closed|closed bank branch|closed hospital|merged|consolidat|closed nursing home", t)),
 ("why_econ",    lambda c, s, d, t: c in ("closedbiz", "industry", "nightlife") or re.search(r"warn notice|plant closing|layoff|closed (shop|store|restaurant|factory|mall)", t)),
 ("why_disaster",lambda c, s, d, t: c in ("contam", "brownfield") or re.search(r"\b(fire|burned|flood|hurricane|sandy|contaminat|spill)\b", t)),
 ("why_move",    lambda c, s, d, t: re.search(r"bypass|ghost town|former settlement|abandoned (rail|road|alignment)|dead mall", t)),
 ("vacant_owned",lambda c, s, d, t: d.startswith("Limbo") or c == "list" or re.search(r"vacant (building|property|house|storefront)|registered vacant", t)),
 ("forsale",     lambda c, s, d, t: re.search(r"for sale|listed for sale|seeking (a )?buyer|redevelopment (plan|area)", t)),
 ("taxsale",     lambda c, s, d, t: d.startswith(("Unsold at tax", "Seized")) or re.search(r"tax sale|sheriff sale|foreclos|tax lien", t)),
 ("mothball",    lambda c, s, d, t: re.search(r"mothball|retired units|caretaker|stabiliz", t)),
 ("d_closed",    lambda c, s, d, t: c in ("closedbiz", "nightlife") and s == "disused"),
 ("d_strip",     lambda c, s, d, t: re.search(r"\b(stripped|scrapp|copper (thieves|stolen)|gutted)\b", t)),
 ("d_graffiti",  lambda c, s, d, t: re.search(r"graffiti|tagged|vandal", t)),
 ("d_flood",     lambda c, s, d, t: re.search(r"flooded|standing water|basement (is )?flood", t)),
 ("d_leak",      lambda c, s, d, t: re.search(r"roof leak|ceiling (has )?(fallen|collapsed)|water damage|mou?ld", t)),
 ("d_floors",    lambda c, s, d, t: re.search(r"floors? (collapsed|rotted|gave way|caving)|rotted floor", t)),
 ("d_roof",      lambda c, s, d, t: d.startswith("Partly demolished") or re.search(r"roof (collapsed|caved|gone|fell)|no roof|partial collapse", t)),
 ("d_trees",     lambda c, s, d, t: re.search(r"trees? (growing|grow) (inside|through|out of)|overgrown", t)),
 ("d_animals",   lambda c, s, d, t: re.search(r"\b(bats|raccoons?|pigeons|birds nest|animals inside)\b", t)),
 ("condemn",     lambda c, s, d, t: d.startswith("Slated for demolition") or re.search(r"unsafe structure|condemn|demolition order|placard", t)),
 ("burn",        lambda c, s, d, t: re.search(r"\b(burned|burnt|arson|fire (destroyed|gutted))\b", t)),
 ("demolish",    lambda c, s, d, t: d.startswith(("Demolished", "No building outline")) or re.search(r"\bdemolished|razed|torn down\b", t)),
 ("reuse",       lambda c, s, d, t: d.startswith(("Active", "Open business listed", "Same name listed")) or re.search(r"reopened|now (a|an|used as)|converted (to|into)|repurposed", t)),
 ("ground",      lambda c, s, d, t: re.search(r"vacant lot|empty lot|cleared lot|now (a )?parking lot", t)),
]
out = {k: {"n": 0, "ex": []} for k, _ in R}; pool = defaultdict(list)
for p in sys.argv[1:]:
    d = json.load(open(p)); m = d["meta"]; C = [c[0] for c in m["cats"]]; ST = m["states"]; CD = m["cond"]
    for s in d["sites"]:
        x = s.get("x") or {}
        t = " ".join([s.get("l", ""), s.get("n", ""), str(x.get("Notes", "")), str(x.get("Reddit: state mentioned", "")), str(x.get("Condition", "")), str(x.get("Now at this spot", "")), str(x.get("Building check", ""))]).lower()
        c, st, cd = C[s["c"]], ST[s["s"]], CD[s.get("cd", 0)] if s.get("cd", 0) < len(CD) else ""
        stn = m["counties"][s["k"]]["st"] if "counties" in m and s.get("k") is not None and s["k"] < len(m["counties"]) else ""
        for k, f in R:
            if f(c, st, cd, t):
                out[k]["n"] += 1
                good = bool(s.get("n")) and not s["n"].startswith(("Near ", "Former house site")) and not re.match(r"^\d", s["n"])
                pool[k].append((good, s.get("rs", 0) or 0, stn, s["n"] if s.get("n") else s.get("l", ""), s.get("l", ""), round(s["a"], 5), round(s["o"], 5), s["i"]))
random.seed(1)
for k, L in pool.items():
    L.sort(key=lambda r: (not r[0], -r[1], random.random()))
    seen = defaultdict(int); ex = []
    for g, rs, stn, n, l, a, o, i in L:
        if seen[stn] >= 4: continue
        seen[stn] += 1; ex.append({"n": n, "l": l, "st": stn, "a": a, "o": o, "i": i})
        if len(ex) >= 14: break
    out[k]["ex"] = ex
json.dump(out, open("site/lifecycle_places.json", "w"), separators=(",", ":"), ensure_ascii=False)
print({k: v["n"] for k, v in out.items()})
