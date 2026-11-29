#!/usr/bin/env python3
"""Tidies the place files before rating: clearer names for categories that overlapped, moves places into the right one
of them, and merges duplicate records of the same place.

  python scripts/tidy.py site/data/sites.json ne/*/site/data/sites.json

Categories that overlapped (four kinds of "camp"):
  youth       Youth, scout and summer camps            (scout camps, summer camps, school camps)
  camp        Campgrounds, RV parks and other camps    (campgrounds, RV parks, camps known only from a closed water system)
  recreation  Resorts, hotels and sports grounds       (resorts, hotels, clubs, former sports fields and recreation grounds)

Duplicates: two records are merged when they have the same name (letters and digits only, at least six) and the same
category and lie within 60 m, or have the same category and lie within 8 m when one has no name. Many come from one
source listing a site several times (an NJDEP brownfield with several program records, a tower registered twice). The
record with more details is kept; the other's details are added under their own keys and its id under "Also recorded as".
"""
import json, math, re, sys
from collections import defaultdict

LABELS = {"youth": "Youth, scout and summer camps", "camp": "Campgrounds, RV parks and other camps",
          "recreation": "Resorts, hotels and sports grounds"}
TO_YOUTH = re.compile(r"(?i)summer camp|scout camp|boy scout|girl scout|youth camp|school camp|4-h camp|ymca camp|church camp|bible camp")
norm = lambda t: "" if re.match(r"(?i)\s*(near |unnamed|untitled)", t or "") else re.sub(r"[^a-z0-9]", "", (t or "").lower())  # names made up from the nearest town do not count


def tidy(path):
    d = json.load(open(path)); m = d.get("meta", d); S = d["sites"]
    keys = [c[0] for c in m["cats"]]
    for i, c in enumerate(m["cats"]):
        if c[0] in LABELS: m["cats"][i] = [c[0], LABELS[c[0]]]
    moved = 0
    if "youth" in keys and "camp" in keys:
        yi, ci = keys.index("youth"), keys.index("camp")
        for s in S:
            if s["c"] == ci and TO_YOUTH.search((s.get("l") or "") + " " + (s.get("n") or "")):
                s["c"] = yi; moved += 1
    grid = defaultdict(list)
    for k, s in enumerate(S): grid[(int(s["a"] * 500), int(s["o"] * 500))].append(k)
    gone = set(); merged = 0
    for k, s in enumerate(S):
        if k in gone: continue
        ns = norm(s.get("n")); gx, gy = int(s["a"] * 500), int(s["o"] * 500)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid[(gx + dx, gy + dy)]:
                    if j <= k or j in gone: continue
                    t = S[j]
                    if t["c"] != s["c"]: continue
                    dist = math.hypot((t["a"] - s["a"]) * 110570, (t["o"] - s["o"]) * 111320 * math.cos(math.radians(s["a"])))
                    nt = norm(t.get("n"))
                    same = (len(ns) >= 6 and ns == nt and dist <= 60) or (dist <= 8 and (not ns or not nt))
                    if not same: continue
                    keep, drop = (s, t) if len(s.get("x", {})) >= len(t.get("x", {})) else (t, s)
                    x = keep.setdefault("x", {})
                    for kk, v in (drop.get("x") or {}).items():
                        if kk not in x: x[kk] = v
                        elif str(v) not in str(x[kk]) and kk != "Also recorded as": x[kk + " (other record)"] = v
                    x["Also recorded as"] = ", ".join(filter(None, [x.get("Also recorded as", ""), drop["i"]]))[:400]
                    for f in ("w", "q", "src"):
                        if not keep.get(f) and drop.get(f): keep[f] = drop[f]
                    if not keep.get("n") and drop.get("n"): keep["n"] = drop["n"]
                    gone.add(j if drop is t else k); merged += 1
                    if drop is s: break
    d["sites"] = [s for k, s in enumerate(S) if k not in gone]
    json.dump(d, open(path, "w"), separators=(",", ":"), ensure_ascii=False)
    print(f"tidy: {path}: {moved} camps moved to youth camps, {merged} duplicate records merged, {len(d['sites'])} places")


if __name__ == "__main__":
    for p in sys.argv[1:] or ["site/data/sites.json"]: tidy(p)
