"""Re-sort places in the built map data into the smaller categories, in place.

    python atlas/scripts/retag.py [--dry] [DATA_DIR ...]

With no folders it does atlas/data and every folder in atlas/regions. For each folder it reads meta.json
(category list, label list, cells), pts.bin (one category byte per place) and n/<cell>.json (names), asks
kinds.recat() for a better category, adds any new category to meta.json, and writes pts.bin and pts.bin.gz
back. Nothing else in the place changes. It is safe to run again: a second run moves nothing.

Why: museums, libraries, cafes, warehouses, laboratories, bookstores, theaters and daycares arrive from
several sources filed as "closed business", "civic" or "building". This puts each kind under its own chip
without a full rebuild. build_all.sh runs it as its last step.
"""
import collections, gzip, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from kinds import NEW_CATS, recat

EXTRA = dict(NEW_CATS)
EXTRA.update({"collection": "Museums, libraries, archives and collections", "nightlife": "Bars, nightclubs, strip clubs and adult venues"})


def retag(base, dry=False):
    mf = os.path.join(base, "meta.json")
    if not os.path.exists(mf): return None
    M = json.load(open(mf, encoding="utf-8")); n = M["n"]; cols = {c[0]: c for c in M["cols"]}
    b = bytearray(open(os.path.join(base, "pts.bin"), "rb").read())
    co, lo = cols["c"][2], cols["li"][2]
    assert cols["c"][1] == "u1" and cols["li"][1] == "u2"
    cats = M["meta"]["cats"]; keys = [k for k, _ in cats]; L = M["L"]
    moved = collections.Counter()
    for cell in M["cells"]:
        key, start, cnt = cell[0], cell[1], cell[2]
        nf = os.path.join(base, "n", key + ".json")
        names = json.load(open(nf, encoding="utf-8")) if os.path.exists(nf) else []
        for x in range(cnt):
            i = start + x
            old = keys[b[co + i]]; lab = L[b[lo + 2 * i] | (b[lo + 2 * i + 1] << 8)]
            new = recat(old, lab, names[x][0] if x < len(names) else "")
            if not new or new == old: continue
            if new not in keys:
                if len(keys) >= 255: continue
                keys.append(new); cats.append([new, EXTRA[new]])
            b[co + i] = keys.index(new); moved[(old, new)] += 1
    for c in cats:   # keep the chip labels current
        if c[0] in EXTRA: c[1] = EXTRA[c[0]]
    if not dry and moved:
        json.dump(M, open(mf, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        open(os.path.join(base, "pts.bin"), "wb").write(b)
        with open(os.path.join(base, "pts.bin.gz"), "wb") as f:
            f.write(gzip.compress(bytes(b), 9, mtime=0))
        fi = os.path.join(HERE, "files_index.py")
        if os.path.exists(fi) and os.path.exists(os.path.join(base, "files.json")): subprocess.run([sys.executable, fi, base], check=False)
    return moved


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--dry"]; dry = "--dry" in sys.argv
    A = os.path.dirname(HERE)
    bases = args or [os.path.join(A, "data")] + sorted(os.path.join(A, "regions", r) for r in os.listdir(os.path.join(A, "regions")))
    tot = collections.Counter()
    for base in bases:
        m = retag(base, dry)
        if m is None: continue
        tot.update(m); print(os.path.basename(base), sum(m.values()), "moved")
    into = collections.Counter()
    for (o, nw), c in tot.items(): into[nw] += c
    print(("Would move" if dry else "Moved"), dict(into.most_common()))
    for (o, nw), c in sorted(tot.items(), key=lambda t: -t[1])[:25]: print(f"  {o} -> {nw}: {c}")
