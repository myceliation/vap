#!/usr/bin/env python3
"""Backtest: how many of the explorer-list places (checked by satellite, on site and in person) the automatic sources
find on their own, which kinds and areas they miss, and what to search for next. Read-only and repeatable: run it
after every rebuild and compare with the earlier runs in raw/backtest_history.csv.

Ground truth = every pin from the shared explorer lists (add_lists.py): pins that matched a place already on the map
(they carry an "Explorer lists" detail) count as found; pins that were added as new "Explorer list finds" were found
by nothing else and count as missed.

  python scripts/backtest.py site/data/sites.json [ne/*/site/data/sites.json ...]
Writes:
  raw/backtest.md            recall overall, by kind of place, by county and by source, and the missed places
  raw/backtest_history.csv   one line per run (date, pins, found, recall), so changes to the scans can be measured
  tools/backtest_boost.txt   class labels whose recall is low; search_sweep.py moves them to the front of the queue
  tools/backtest_leads.txt   name|town|state of every missed named pin; search_sweep.py searches each one by name
Nothing on the map is changed.
"""
import csv, json, math, os, re, sys, time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools")); sys.path.insert(0, HERE)
try:
    import news_scan as ns
    CLASSES = ns.CLASSES
except Exception:
    CLASSES = []


def source_of(i):
    for p, n in (("lst", "explorer list"), ("cur", "checked by hand"), ("ov", "Overture"), ("fsq", "Foursquare"), ("nces", "NCES schools"),
                 ("cms", "CMS hospitals"), ("fdic", "FDIC banks"), ("news", "news and search"), ("wk", "wrecks and yards"), ("rd", "Reddit"),
                 ("col", "collections"), ("n", "OpenStreetMap"), ("w", "OpenStreetMap"), ("r", "OpenStreetMap"), ("Q", "Wikidata")):
        if i.startswith(p): return n
    return "other: " + re.sub(r"\d.*", "", i)[:8]


def class_of(name):
    t = (name or "").lower()
    for tier, lab, words in CLASSES:
        if any(re.search(r"\b" + re.escape(w.lower()) + r"\b", t) for w in [lab] + words): return lab
    return "unnamed or general"


def main(paths):
    rows = []
    for p in paths:
        d = json.load(open(p)); m = d["meta"]; cats = [c[0] for c in m["cats"]]; li = cats.index("list") if "list" in cats else -1
        auto = [s for s in d["sites"] if s.get("c") != li and not s["i"].startswith(("lst", "cur"))]
        grid = defaultdict(list)
        for s in auto: grid[(int(s["a"] * 100), int(s["o"] * 100))].append(s)
        def near(s, km):
            best, bd = None, 9e9
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for t in grid[(int(s["a"] * 100) + dy, int(s["o"] * 100) + dx)]:
                        dd = math.hypot((t["a"] - s["a"]) * 110.57, (t["o"] - s["o"]) * 111.32 * math.cos(math.radians(s["a"])))
                        if dd < bd: best, bd = t, dd
            return (best, bd) if bd <= km else (best, bd)
        for s in d["sites"]:
            found = "Explorer lists" in s.get("x", {})
            if not found and s.get("c") != li: continue
            c = m["counties"][s["k"]]
            t, dist = (s, 0.0) if found else near(s, 1.0)
            rows.append({"name": s.get("n") or "", "county": f"{c['n']}, {c['st']}", "state": c["st"], "found": found,
                         "source": source_of(s["i"]) if found else "", "cat": m["cats"][s["c"]][1] if found else "",
                         "class": class_of(s.get("n")), "near": (t.get("n") or m["cats"][t["c"]][1]) if t is not None and not found else "",
                         "near_km": round(dist, 2) if not found and dist < 9e8 else "", "a": s["a"], "o": s["o"]})
    # what is at each missed pin: the business or building listed within 80 m in Overture's places, if any
    miss = [r for r in rows if not r["found"]]
    pq = next((x for x in ("ne/raw/places_all.parquet", "raw/overture/all.parquet") if os.path.exists(x)), None)
    if pq and miss:
        try:
            import duckdb
            c = duckdb.connect(); c.execute("CREATE TABLE m(id INT, a DOUBLE, o DOUBLE)")
            c.executemany("INSERT INTO m VALUES (?,?,?)", [(i, r["a"], r["o"]) for i, r in enumerate(miss)])
            q = f"""SELECT id, cat, name FROM (SELECT m.id, p.cat, p.name, row_number() OVER (PARTITION BY m.id ORDER BY (p.lat-m.a)^2+((p.lon-m.o)*0.76)^2) k
                    FROM m JOIN '{pq}' p ON p.lat BETWEEN m.a-0.0008 AND m.a+0.0008 AND p.lon BETWEEN m.o-0.001 AND m.o+0.001) WHERE k=1"""
            for i, cat, nm in c.execute(q).fetchall():
                miss[i]["poi"] = (cat or "").replace("_", " "); miss[i]["poi_name"] = nm or ""
        except Exception as e:
            print("backtest: could not look up places at the missed pins:", e)
    def kind(r):
        if r["found"]: return r["cat"]
        p = r.get("poi")
        if not p: return "no business listed there (house, land or unlisted building)"
        for tier, lab, words in CLASSES:
            if any(w.lower() in p or p in w.lower() for w in [lab] + words if len(w) > 3): return lab
        return p
    for r in rows: r["class"] = kind(r)
    n, f = len(rows), sum(r["found"] for r in rows)
    os.makedirs("raw", exist_ok=True)
    def table(key):
        g = defaultdict(lambda: [0, 0])
        for r in rows: g[r[key]][0] += 1; g[r[key]][1] += r["found"]
        return sorted(g.items(), key=lambda kv: (kv[1][1] / kv[1][0], -kv[1][0]))
    # recall by kind compares found pins (their map category) with missed pins (what is listed at the spot)
    L = [f"# Backtest {time.strftime('%Y-%m-%d')}", "", f"Explorer-list pins: {n}. Found by the automatic sources: {f} ({100 * f / max(n, 1):.0f}%).", "",
         "## By kind of place (worst first)", "", "| kind | pins | found | recall |", "|---|---|---|---|"]
    L += [f"| {k} | {a} | {b} | {100 * b / a:.0f}% |" for k, (a, b) in table("class")]
    L += ["", "## By county (worst first, 3 or more pins)", "", "| county | pins | found | recall |", "|---|---|---|---|"]
    L += [f"| {k} | {a} | {b} | {100 * b / a:.0f}% |" for k, (a, b) in table("county") if a >= 3]
    L += ["", "## Which source found them", ""] + [f"- {k}: {v}" for k, v in Counter(r["source"] for r in rows if r["found"]).most_common()]
    L += ["", "## Missed places", "", "| name | county | listed there now | nearest automatic place | km |", "|---|---|---|---|---|"]
    L += [f"| {r['name'] or '(no name)'} | {r['county']} | {r.get('poi_name') or ''} {('(' + r['poi'] + ')') if r.get('poi') else ''} | {r['near']} | {r['near_km']} |" for r in sorted(rows, key=lambda r: r["county"]) if not r["found"]]
    open("raw/backtest.md", "w").write("\n".join(L) + "\n")
    hp = "raw/backtest_history.csv"; new = not os.path.exists(hp)
    with open(hp, "a", newline="") as fh:
        w = csv.writer(fh)
        if new: w.writerow(["date", "pins", "found", "recall"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M"), n, f, round(f / max(n, 1), 3)])
    td = os.path.join(HERE, "..", "tools") if os.path.isdir(os.path.join(HERE, "..", "tools")) else HERE
    labels = {lab for _, lab, _ in CLASSES}
    weak = [k for k, v in Counter(r["class"] for r in rows if not r["found"]).most_common() if k in labels and v >= 2]
    wc = [k for k, (a, b) in table("county") if a >= 3 and b / a < 0.35]
    open(os.path.join(td, "backtest_boost.txt"), "w").write("# made by backtest.py: kinds and counties the automatic sources miss most; search_sweep.py runs these first\n"
        + "".join(k + "\n" for k in weak) + "".join("county:" + k + "\n" for k in wc))
    with open(os.path.join(td, "backtest_leads.txt"), "w", encoding="utf-8") as fh:
        fh.write("# name|town|state of explorer-list places the automatic sources missed; search_sweep.py searches each by name\n")
        for r in rows:
            if not r["found"] and len(r["name"]) > 4 and not re.match(r"(?i)^(untitled|dropped pin|pin|place|\d)", r["name"]):
                fh.write(f"{r['name']}|{r['county'].split(',')[0]}|{r['state']}\n")
    print(f"backtest: {f} of {n} explorer-list pins found by other sources ({100 * f / max(n, 1):.0f}%); weak kinds: {', '.join(weak[:8]) or 'none'}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["site/data/sites.json"])
