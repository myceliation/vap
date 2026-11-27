"""Small and family burial grounds (amenity=grave_yard), plus cemeteries tagged abandoned/disused/historic, in the region."""
import pickle, json, subprocess, os, math
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
URL = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
for y in range(math.floor(y0), math.ceil(y1)):
    for x in range(math.floor(x0), math.ceil(x1)):
        fn = f"raw/grave/{y}_{x}.json"
        if os.path.exists(fn): continue
        b = f"({y},{x},{y+1},{x+1})"
        q = f'[out:json][timeout:240];(nwr["amenity"="grave_yard"]{b};nwr["landuse"="cemetery"]["abandoned"]{b};nwr["abandoned:landuse"="cemetery"]{b};nwr["disused:amenity"="grave_yard"]{b};nwr["historic"="cemetery"]{b};);out tags center qt;'
        r = subprocess.run(["curl", "-s", "-m", "260", "--data-urlencode", "data=" + q, URL], capture_output=True, text=True)
        try: json.loads(r.stdout); open(fn, "w").write(r.stdout); print(y, x, flush=True)
        except Exception: print("fail", y, x, r.stdout[:80], flush=True)
out = []
for f in os.listdir("raw/grave"):
    for e in json.load(open("raw/grave/" + f)).get("elements", []):
        c = e.get("center") or e
        if "lat" in c: out.append({"lat": c["lat"], "lon": c["lon"], "id": e["type"][0] + str(e["id"]), "t": e.get("tags", {})})
json.dump(out, open("raw/osm_graves.json", "w")); print("features", len(out))
