"""Bunkers for the whole map area (OpenStreetMap), plus a slow retry of the Wikidata part of fetch_more_classes.py
when the Wikidata query service is rate-limiting (one request a minute). Adds to raw/more_classes.json."""
import json, time, urllib.parse, urllib.request, os, sys
sys.path.insert(0, os.path.dirname(__file__))
EP = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
UA = {"User-Agent": "decay-atlas/1.0 (https://myceliation.github.io/vap/)"}
S0, W0, N0, E0 = 37.8, -80.6, 52.0, -59.5
out = json.load(open("raw/more_classes.json")) if os.path.exists("raw/more_classes.json") else []
have = {o["id"] for o in out}
Q = ('[out:json][timeout:180];(nwr["military"="bunker"]({b});nwr["building"="bunker"]({b});nwr["bunker_type"]({b});nwr["historic"="bunker"]({b});'
     'nwr["disused:military"="bunker"]({b});nwr["abandoned:military"="bunker"]({b});nwr["historic"="bunker"]({b}););out center tags;')
nb = 0
for la in [S0 + 3 * i for i in range(5)]:
    for lo in [W0 + 3 * j for j in range(8)]:
        if la >= N0 or lo >= E0: continue
        b = f"{la},{lo},{min(la + 3, N0)},{min(lo + 3, E0)}"; els = []
        for tries in range(4):
            try:
                req = urllib.request.Request(EP, data=urllib.parse.urlencode({"data": Q.format(b=b)}).encode(), headers=UA)
                els = json.load(urllib.request.urlopen(req, timeout=240))["elements"]; break
            except Exception as e:
                print("retry", b, e, flush=True); time.sleep(20 * (tries + 1))
        for e in els:
            i = f"{e['type'][0]}{e['id']}"
            if i in have: continue
            t = e.get("tags", {}); la_, lo_ = (e.get("lat"), e.get("lon")) if "lat" in e else (e.get("center", {}).get("lat"), e.get("center", {}).get("lon"))
            if la_ is None: continue
            have.add(i); nb += 1
            life = next((k.split(":")[0] for k in t if k.split(":")[0] in ("disused", "abandoned", "demolished", "ruins")), None)
            out.append({"src": "osm", "id": i, "lat": round(la_, 6), "lon": round(lo_, 6), "kind": "bunker", "life": life or "historic", "name": t.get("name") or "",
                        "ruins": t.get("ruins") == "yes", "tags": {k: v for k, v in t.items() if k in ("bunker_type", "military", "historic", "building", "access", "description", "start_date", "end_date", "wikidata")}})
        print(b, len(els), flush=True); time.sleep(2)
print("bunkers", nb, flush=True)
json.dump(out, open("raw/more_classes.json", "w"))

# Wikidata, slowly
import importlib.util
spec = importlib.util.spec_from_file_location("fmc_sparql", os.path.join(os.path.dirname(__file__), "fetch_more_classes.py"))
src = open(spec.origin).read(); SPARQL = src[src.index('SPARQL = """') + 12: src.index('"""', src.index('SPARQL = """') + 12)]
wd = 0; qids = {o["id"] for o in out if o["src"] == "wikidata"}
for la in (S0, S0 + 7.1):
    for lo in (W0, W0 + 7, W0 + 14):
        q = SPARQL % (lo, la, min(lo + 7, E0), min(la + 7.1, N0))
        for tries in range(3):
            try:
                req = urllib.request.Request("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q, "format": "json"}), headers={**UA, "Accept": "application/sparql-results+json"})
                rows = json.load(urllib.request.urlopen(req, timeout=120))["results"]["bindings"]; break
            except Exception as e:
                print("wikidata", la, lo, e, flush=True); rows = []; time.sleep(65)
        for r in rows:
            qid = r["x"]["value"].rsplit("/", 1)[1]
            if qid in qids: continue
            qids.add(qid); wd += 1
            lo_, la_ = map(float, r["coord"]["value"].replace("Point(", "").rstrip(")").split())
            cl = r["cl"]["value"].lower()
            k = "cave" if "cave" in cl or "rock shelter" in cl or "lava" in cl else "castle" if "castle" in cl or "château" in cl else "rink" if "rink" in cl else \
                "waterpark" if "water park" in cl else "play" if "trampoline" in cl or "entertainment" in cl or "arcade" in cl else "bowling" if "bowling" in cl else \
                "gym" if "gym" in cl or "fitness" in cl or "health club" in cl else "rec"
            out.append({"src": "wikidata", "id": qid, "lat": round(la_, 6), "lon": round(lo_, 6), "kind": k, "life": "closed" if r.get("end") else None, "name": r["xLabel"]["value"],
                        "ruins": "ruin" in cl, "tags": {"type": cl, "end": (r.get("end") or {}).get("value", "")[:10], "article": (r.get("art") or {}).get("value", "")}})
        print("wikidata tile", la, lo, len(rows), flush=True); time.sleep(65)
print("wikidata", wd)
json.dump(out, open("raw/more_classes.json", "w"))
