"""Every OSM feature in the map region whose name looks like a camp, resort or lodge (any tags), for exact-location matching."""
import pickle, json, subprocess, os, math
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
URL = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
RE = "([Cc]amp|[Ss]cout|YMCA|YWCA|4-H|[Rr]esort|[Ll]odge|[Hh]otel|[Cc]ountry [Cc]lub|[Bb]ungalow|[Rr]etreat|[Cc]olony)"
out = []
y = math.floor(y0 * 2) / 2
while y < y1:
    x = math.floor(x0 * 2) / 2
    while x < x1:
        fn = f"raw/names/{y}_{x}.json"
        if not os.path.exists(fn):
            q = f'[out:json][timeout:180];(nwr["name"~"{RE}"]({y},{x},{y+0.5},{x+0.5});nwr["old_name"~"{RE}"]({y},{x},{y+0.5},{x+0.5}););out tags center qt;'
            r = subprocess.run(["curl", "-s", "-m", "200", "--data-urlencode", "data=" + q, URL], capture_output=True, text=True)
            try: json.loads(r.stdout); open(fn, "w").write(r.stdout)
            except Exception: print("fail", y, x, r.stdout[:100], flush=True)
        x += 0.5
    y += 0.5
for f in os.listdir("raw/names"):
    for e in json.load(open("raw/names/" + f)).get("elements", []):
        c = e.get("center") or e; t = e.get("tags", {})
        if "lat" in c: out.append([round(c["lat"], 5), round(c["lon"], 5), t.get("name", ""), t.get("old_name", ""), e["type"][0] + str(e["id"]),
                                   ";".join(f"{k}={v}" for k, v in t.items() if k in ("tourism", "leisure", "landuse", "building", "historic", "amenity", "abandoned", "disused", "ruins", "boundary", "place")) ])
json.dump(out, open("raw/osm_names.json", "w")); print("named features", len(out))
