#!/usr/bin/env python3
"""Links explorer and local-history write-ups found by the link crawl (tools/link_crawl.py) to places already on the
map, by name. Most write-ups leave out the exact location on purpose, so they are matched only when the page title
names a place that is on the map in the same state, with a name of two or more distinctive words.

  python scripts/add_writeups.py site/data/sites.json ne/*/site/data/sites.json
Adds a "Write-ups" detail (page title and link) to each matched place. Reads raw/crawl/named_pages.json.
"""
import json, os, re, sys
from collections import Counter, defaultdict

SRC = "raw/crawl/named_pages.json"
GENERIC = {"the", "a", "an", "of", "and", "in", "at", "old", "former", "abandoned", "ruins", "lost", "forgotten", "house", "school", "church",
           "hotel", "mill", "farm", "camp", "building", "park", "part", "revisited", "visit", "trip", "day", "photos", "photo", "tour", "home"}
norm = lambda t: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (t or "").lower())).strip()


def page_names(pages):
    by_host = defaultdict(list)
    for u, p in pages.items(): by_host[p["host"]].append((u, p))
    out = []
    for h, L in by_host.items():
        segs = Counter(seg.strip() for _, p in L for seg in re.split(r"\s[|:\-–—»]\s|:\s", p["title"]))
        for u, p in L:
            parts = [x.strip() for x in re.split(r"\s[|:\-–—»]\s|:\s", p["title"]) if x.strip() and (segs[x.strip()] < 3 or len(L) < 3)]
            for x in parts:
                n = norm(re.sub(r"^(the )?(ruins of|remains of|abandoned|forgotten|the lost)\s+", "", x, flags=re.I))
                words = [w for w in n.split() if w not in GENERIC]
                if len(words) >= 2 or (len(words) == 1 and len(words[0]) >= 9):
                    out.append((n, p.get("state", ""), u, p["title"]))
    return out


def main(paths):
    if not os.path.exists(SRC): print("writeups: no crawl pages yet"); return
    names = page_names(json.load(open(SRC)))
    for path in paths:
        d = json.load(open(path)); m = d["meta"]; S = d["sites"]; idx = defaultdict(list)
        for s in S:
            if s.get("n"): idx[norm(s["n"])].append(s)
        n = 0
        for nm, st, url, title in names:
            for s in idx.get(nm, []):
                if st and m["counties"][s["k"]]["st"] != st: continue
                x = s.setdefault("x", {}); cur = x.get("Write-ups", "")
                if url in cur: continue
                x["Write-ups"] = (cur + "; " if cur else "") + f"{title} ({url})"; n += 1
        json.dump(d, open(path, "w"), separators=(",", ":"), ensure_ascii=False)
        print(f"writeups: {n} links added in {path}")


if __name__ == "__main__":
    main(sys.argv[1:])
