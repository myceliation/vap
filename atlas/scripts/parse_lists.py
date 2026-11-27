"""Former Carnegie libraries (Wikipedia lists, NJ/PA/NY), lost ski areas (NELSAP NJ/NY pages), and former NJ malls (Wikipedia):
parse names and towns, then geocode with Nominatim (cached, 1 request a second)."""
import re, json, os, subprocess, time, urllib.parse, html
def clean(w):
    w = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", w, flags=re.S)
    w = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", w); w = re.sub(r"\{\{[^}]*\}\}", "", w); w = re.sub(r"'''?|<[^>]+>", "", w)
    return w.strip(" |\n")
out = []
for st, f in (("New Jersey", "NJ"), ("Pennsylvania", "PA"), ("New York", "NY")):
    t = open(f"raw/more/List_of_Carnegie_libraries_in_{st.replace(' ', '_')}.wiki").read()
    for row in re.split(r"\n\|-+", t):
        m = re.search(r"\{\{Carnegie library (former|demolished|[a-z ]*?)\s*color\}\}", row)
        if not m or m.group(1).strip() not in ("former", "demolished"): continue
        cells = [c for c in re.split(r"\n\|", "\n" + row.strip()) if c.strip()]
        try:
            name = clean(cells[1].split("color}}", 1)[-1]); muni = clean(cells[2])
            addr = clean(cells[6]) if len(cells) > 6 else ""; status = clean(cells[7]) if len(cells) > 7 else ""
        except IndexError: continue
        out.append({"kind": "carnegie", "state": f, "name": f"Carnegie library, {name}", "town": muni, "addr": addr, "note": status, "demolished": m.group(1).strip() == "demolished"})
for s, f in (("nj", "NJ"), ("ny", "NY")):
    h = open(f"raw/more/nelsap_{s}.html", encoding="latin-1").read()
    for m in re.finditer(r'<a href="([a-z0-9_]+\.html)"[^>]*>([^<]+)</a>\s*~\s*([^<\n]*)', h, re.I):
        town = html.unescape(m.group(3)).split("(")[0].strip(" ,")
        if not town: continue
        out.append({"kind": "ski", "state": f, "name": html.unescape(m.group(2)).strip(), "town": town.replace(", NY", "").replace(", NJ", ""), "url": f"https://www.nelsap.org/{s}/{m.group(1)}"})
t = open("raw/more/List_of_shopping_malls_in_New_Jersey.wiki").read(); t = t[t.find("==Former shopping malls=="):]; t = t[:t.find("\n|}")]
for row in re.split(r"\n\|-", t)[2:]:
    cells = [clean(c) for c in re.split(r"\n\|", "\n" + row.strip()) if c.strip()]
    if len(cells) >= 6: out.append({"kind": "mall", "state": "NJ", "name": cells[0], "town": cells[1], "sqft": cells[2], "opened": cells[4], "closed": cells[5], "note": cells[-1][:300]})
cache = json.load(open("raw/more/geocache.json")) if os.path.exists("raw/more/geocache.json") else {}
SN = {"NJ": "New Jersey", "PA": "Pennsylvania", "NY": "New York"}
for r in out:
    qs = ([f"{r['addr']}, {r['town']}, {SN[r['state']]}"] if r.get("addr") else []) + [f"{r['name'].replace('Carnegie library, ', '')}, {r['town']}, {SN[r['state']]}", f"{r['town']}, {SN[r['state']]}"]
    for i, q in enumerate(qs):
        if q not in cache:
            u = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1, "countrycodes": "us"})
            res = subprocess.run(["curl", "-s", "-m", "20", "-A", "DecayAtlas/0.1 (github.com/myceliation/vap)", u], capture_output=True, text=True)
            try: j = json.loads(res.stdout); cache[q] = [float(j[0]["lat"]), float(j[0]["lon"]), j[0].get("class"), j[0].get("type")] if j else None
            except Exception: cache[q] = None
            time.sleep(1.1)
        if cache[q]:
            r["lat"], r["lon"] = cache[q][0], cache[q][1]; r["lp"] = 0 if (i == 0 and r.get("addr")) or (i == 0 and r["kind"] != "carnegie" and cache[q][2] not in ("place", "boundary")) or (r.get("addr") is None and i == 0 and cache[q][2] not in ("place", "boundary")) else (0 if i < len(qs) - 1 and cache[q][2] not in ("place", "boundary") else 1)
            break
json.dump(cache, open("raw/more/geocache.json", "w")); json.dump(out, open("raw/more/lists.json", "w"))
import collections; print(collections.Counter((r["kind"], "lp" in r and r["lp"]) for r in out))
