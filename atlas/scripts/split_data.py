"""Split site/data/sites.json for the web page, sized so a whole Northeast build stays light on a phone.

  meta.json      categories, labels, counties, the cell index and the column layout (small; loaded first)
  pts.bin.gz     every place as fixed-width columns: position, category, status, condition, precision, rating,
                 size, county, label, index in its county file. Gzipped; the page unpacks it with
                 DecompressionStream. pts.bin is the same data unpacked, for browsers without it.
  n/<cell>.json  names and short descriptions, one file per 1-degree cell, loaded when a cell's places are listed,
                 searched or opened. Places in pts.bin are sorted by cell, so each cell is one run of rows.
  d/<county>.json  full details for each place, loaded when its card opens.
"""
import gzip, json, math, os, struct
d = json.load(open("site/data/sites.json")); S = d["sites"]; meta = d["meta"]; meta.setdefault("tt", ["Steady or growing town", "Shrinking town", "Town trend unknown"])
if "Not rated" not in meta["tiers"]: meta["tiers"].append("Not rated")  # regions whose places could not all be rated share this list
def cell(s): return f"{math.floor(s['a'])}_{math.floor(s['o'])}"
S.sort(key=lambda s: (cell(s), s["a"], s["o"]))
L = []; Li = {}; per = {}; cells = []
CORE = {"a", "o", "c", "s", "cd", "lp", "k", "r", "rs", "sz", "tt", "l", "n", "d"}
cols = {"lat": ("i4", []), "lon": ("i4", []), "c": ("u1", []), "s": ("u1", []), "cd": ("u1", []), "lp": ("u1", []), "r": ("u1", []),
        "rs": ("u1", []), "sz": ("u1", []), "tt": ("u1", []), "k": ("u2", []), "li": ("u2", []), "j": ("u4", [])}
names = {}
for s in S:
    l = s.get("l", "")
    if l not in Li: Li[l] = len(L); L.append(l)
    k = s["k"]; per.setdefault(k, [])
    j = len(per[k]); per[k].append({kk: v for kk, v in s.items() if kk not in CORE or kk == "d"})
    ck = cell(s)
    if not cells or cells[-1][0] != ck: cells.append([ck, len(cols["lat"][1]), 0])
    cells[-1][2] += 1
    for key, v in (("lat", round(s["a"] * 1e5)), ("lon", round(s["o"] * 1e5)), ("c", s["c"]), ("s", s["s"]), ("cd", s.get("cd", 0)), ("lp", s.get("lp", 0)),
                   ("r", s.get("r", 3)), ("rs", s.get("rs", 0)), ("sz", s.get("sz", 4)), ("tt", s.get("tt", 2)), ("k", k), ("li", Li[l]), ("j", j)):
        cols[key][1].append(v)
    names.setdefault(ck, []).append([s.get("n") or "", (s.get("d") or "")[:90]])
assert len(L) < 65536 and len(meta["counties"]) < 65536
n = len(S); buf = bytearray(); layout = []
for key, (t, vals) in cols.items():
    fmt = {"i4": "i", "u1": "B", "u2": "H", "u4": "I"}[t]
    while len(buf) % 4: buf.append(0)  # typed arrays need aligned offsets
    layout.append([key, t, len(buf)]); buf += struct.pack(f"<{n}{fmt}", *vals)
OUT = os.environ.get("OUT", "site/data")
os.makedirs("site/data/d", exist_ok=True); os.makedirs("site/data/n", exist_ok=True)
for sub in ("d", "n"):
    for f in os.listdir(f"site/data/{sub}"): os.remove(f"site/data/{sub}/{f}")
for k, arr in per.items():
    json.dump(arr, open(f"site/data/d/{k}.json", "w"), separators=(",", ":"), ensure_ascii=False)
for ck, arr in names.items():
    json.dump(arr, open(f"site/data/n/{ck}.json", "w"), separators=(",", ":"), ensure_ascii=False)
open("site/data/pts.bin", "wb").write(buf)
open("site/data/pts.bin.gz", "wb").write(gzip.compress(bytes(buf), 9))
# the same columns as plain JSON, only for viewers that refuse binary files (the Claude artifact preview); not published to GitHub
json.dump({k: v for k, (t, v) in cols.items()}, open("site/data/pts.json", "w"), separators=(",", ":"))
json.dump({"meta": meta, "L": L, "n": n, "cols": layout, "cells": cells}, open("site/data/meta.json", "w"), separators=(",", ":"), ensure_ascii=False)
if os.path.exists("site/data/core.json"): os.remove("site/data/core.json")
gz = lambda p: len(gzip.compress(open(p, "rb").read(), 9))
nm = sorted(gz(f"site/data/n/{c}.json") for c in names)
print(f"{n} places | meta {gz('site/data/meta.json')/1e3:.0f} kB gz | pts {len(buf)/1e6:.1f} MB raw, {os.path.getsize('site/data/pts.bin.gz')/1e6:.2f} MB gz | "
      f"{len(names)} name cells, median {nm[len(nm)//2]/1e3:.0f} kB, largest {nm[-1]/1e3:.0f} kB gz | {len(per)} county detail files")
