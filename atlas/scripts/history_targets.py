"""Named places to look up in DPLA and the Smithsonian (history_links.py on the PC).  -> raw/history/targets.json"""
import json, re, sys, os
GEN = re.compile(r"^(near |former house site|\d|unnamed|abandoned |closed |vacant |building$|house$|ruins?$|dam$|bridge$|mine$|quarry$|pit$|prospect$)", re.I)
out = []
for p in sys.argv[1:]:
    d = json.load(open(p)); m = d["meta"]; CN = m.get("counties", []); C = [c[0] for c in m["cats"]]
    for s in d["sites"]:
        if C[s["c"]] in ("closedbiz", "nightlife", "list", "business"): continue          # chain stores and listings rarely have archive records
        n = (s.get("n") or "").strip()
        if len(n) < 6 or GEN.search(n) or len(re.findall(r"[A-Za-z]{3,}", n)) < 2: continue
        c = CN[s["k"]] if s.get("k") is not None and s["k"] < len(CN) else {}
        out.append([(s.get("rs") or 0) + (5 if s["i"].startswith("cur") else 0), s["i"], n, c.get("n", ""), c.get("st", ""), round(s["a"], 4), round(s["o"], 4)])
out = [x[1:] for x in sorted(out, key=lambda x: -x[0])]            # best-rated and hand-checked places first
os.makedirs("raw/history", exist_ok=True); json.dump(out, open("raw/history/targets.json", "w"))
print("named places:", len(out))
