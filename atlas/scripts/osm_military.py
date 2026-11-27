"""OSM features in the region named like Nike / missile / radar / battery / fort / armory, or tagged as former military (any lifecycle prefix)."""
import pickle, json, subprocess, os, math
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
URL = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
out = []
for y in range(math.floor(y0), math.ceil(y1)):
    for x in range(math.floor(x0), math.ceil(x1)):
        fn = f"raw/mil/{y}_{x}.json"
        if not os.path.exists(fn):
            b = f"({y},{x},{y+1},{x+1})"
            q = (f'[out:json][timeout:240];(nwr["name"~"Nike|[Mm]issile|[Rr]adar|NY-[0-9]|PH-[0-9]|Battery|Fort |Armory|Arsenal|Air Force|Naval|Army|Proving Ground|Ordnance"]{b};'
                 f'nwr["military"]{b};nwr["disused:military"]{b};nwr["abandoned:military"]{b};nwr["historic"~"fort|battery|bunker|military"]{b};nwr["landuse"="military"]{b};);out tags center qt;')
            r = subprocess.run(["curl", "-s", "-m", "260", "--data-urlencode", "data=" + q, URL], capture_output=True, text=True)
            try: json.loads(r.stdout); open(fn, "w").write(r.stdout)
            except Exception: print("fail", y, x, r.stdout[:80], flush=True); continue
        print(y, x, flush=True)
for f in os.listdir("raw/mil"):
    for e in json.load(open("raw/mil/" + f)).get("elements", []):
        c = e.get("center") or e; t = e.get("tags", {})
        if "lat" in c: out.append({"lat": c["lat"], "lon": c["lon"], "id": e["type"][0] + str(e["id"]), "t": t})
json.dump(out, open("raw/osm_military.json", "w")); print("features", len(out))
