"""OSM orchards in the region (current and abandoned/disused lifecycle tags), with centres, for the abandoned-orchard layer."""
import pickle, json, subprocess, os, math
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
URL = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
for y in range(math.floor(y0), math.ceil(y1)):
    for x in range(math.floor(x0), math.ceil(x1)):
        fn = f"raw/orchard/osm_{y}_{x}.json"
        if os.path.exists(fn): continue
        b = f"({y},{x},{y+1},{x+1})"
        q = f'[out:json][timeout:200];(nwr["landuse"="orchard"]{b};nwr["abandoned:landuse"="orchard"]{b};nwr["disused:landuse"="orchard"]{b};nwr["was:landuse"="orchard"]{b};nwr["name"~"[Oo]rchard"]["landuse"!="residential"]["highway"!~"."]{b};);out tags center qt;'
        r = subprocess.run(["curl", "-s", "-m", "220", "--data-urlencode", "data=" + q, URL], capture_output=True, text=True)
        try: json.loads(r.stdout); open(fn, "w").write(r.stdout); print(y, x, flush=True)
        except Exception: print("fail", y, x, r.stdout[:80], flush=True)
out = []
for f in os.listdir("raw/orchard"):
    if not f.startswith("osm_"): continue
    for e in json.load(open("raw/orchard/" + f)).get("elements", []):
        c = e.get("center") or e
        if "lat" in c: out.append({"lat": c["lat"], "lon": c["lon"], "id": e["type"][0] + str(e["id"]), "t": e.get("tags", {})})
json.dump(out, open("raw/orchard/osm.json", "w")); print("features", len(out))
