#!/usr/bin/env python3
"""Shrinks the base-map and line files by writing each run of coordinates as an encoded polyline string
(Google's Encoded Polyline Algorithm: each value is rounded, stored as the difference from the one before, and
written five bits per character). A list of [lat, lon] pairs becomes "~<digits><code>", for example "~4_p~iF~ps|U".
The page turns these strings back into pairs as each file loads (unpoly in index.html), so nothing else changes.

Files are typically 3 to 5 times smaller before compression and much faster for a phone or TV to read, because the
browser parses a few long strings instead of hundreds of thousands of small arrays.

  python scripts/polyencode.py site/data          (base*.json, lines*.json, b/, l/, st/, st_half/ in place)
Running it twice is harmless: lists already encoded are strings and are left alone.
"""
import json, os, sys


def enc_num(v):
    v = ~(v << 1) if v < 0 else (v << 1)
    out = []
    while v >= 0x20:
        out.append(chr((0x20 | (v & 0x1f)) + 63)); v >>= 5
    out.append(chr(v + 63))
    return "".join(out)


def digits(x):
    s = repr(float(x))
    return 0 if "e" in s else len(s.split(".")[1].rstrip("0"))


def is_pairs(a):
    return isinstance(a, list) and len(a) >= 2 and all(isinstance(p, list) and len(p) == 2 and all(isinstance(q, (int, float)) and not isinstance(q, bool) for q in p) for p in a)


def encode(a):
    d = min(6, max(max(digits(p[0]), digits(p[1])) for p in a))
    f = 10 ** d; pa = po = 0; out = ["~", str(d)]
    for la, lo in a:
        ia, io = round(la * f), round(lo * f)
        out.append(enc_num(ia - pa)); out.append(enc_num(io - po)); pa, po = ia, io
    return "".join(out)


def walk(o):
    if is_pairs(o): return encode(o)
    if isinstance(o, list): return [walk(x) for x in o]
    if isinstance(o, dict): return {k: walk(v) for k, v in o.items()}
    return o


def do(path):
    raw = open(path, encoding="utf-8").read()
    new = json.dumps(walk(json.loads(raw)), separators=(",", ":"), ensure_ascii=False)
    if len(new) < len(raw):
        open(path, "w", encoding="utf-8").write(new)
    return len(raw), min(len(raw), len(new))


def dec(t):
    d = int(t[1]); f = 10 ** d; out = []; i, a, o = 2, 0, 0
    while i < len(t):
        for k in (0, 1):
            r = sh = 0
            while True:
                b = ord(t[i]) - 63; i += 1; r |= (b & 31) << sh; sh += 5
                if b < 32: break
            v = ~(r >> 1) if r & 1 else r >> 1
            if k: o += v
            else: a += v
        out.append([round(a / f, d), round(o / f, d)])
    return out


def unpoly(x):
    """Turns encoded runs back into [lat, lon] lists (for scripts that read the base-map files)."""
    if isinstance(x, str): return dec(x) if len(x) > 2 and x[0] == "~" and x[1].isdigit() else x
    if isinstance(x, list): return [unpoly(v) for v in x]
    if isinstance(x, dict): return {k: unpoly(v) for k, v in x.items()}
    return x


def load(path):
    return unpoly(json.load(open(path, encoding="utf-8")))


def main(root):
    a = b = n = 0
    files = [os.path.join(root, f) for f in os.listdir(root) if f.startswith(("base", "lines")) and f.endswith(".json")]
    for sub in ("b", "l", "st", "st_half"):
        d = os.path.join(root, sub)
        if os.path.isdir(d): files += [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json") and f != "index.json"]
    for p in files:
        x, y = do(p); a += x; b += y; n += 1
    print(f"polyencode: {n} files, {a/1e6:.1f} MB -> {b/1e6:.1f} MB")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site/data")
