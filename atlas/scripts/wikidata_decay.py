"""Wikidata items inside the map region that have a demolished/dissolved date (P576), an 'abandoned'/'disused'/'ruins'/'demolished' state of use (P5817),
or are ghost towns / ruins / abandoned villages. Run in 1-degree boxes."""
import json, subprocess, urllib.parse, pickle, math, time
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
Q = """SELECT ?i ?iLabel ?c ?typeLabel ?end ?stateLabel ?art WHERE {
 SERVICE wikibase:box { ?i wdt:P625 ?c. bd:serviceParam wikibase:cornerSouthWest "Point(%f %f)"^^geo:wktLiteral. bd:serviceParam wikibase:cornerNorthEast "Point(%f %f)"^^geo:wktLiteral. }
 { ?i wdt:P576 ?end } UNION { ?i wdt:P5817 ?state. VALUES ?state { wd:Q11902211 wd:Q56556915 wd:Q109607 wd:Q30108381 wd:Q75505084 } }
 UNION { ?i wdt:P31 ?gt. VALUES ?gt { wd:Q74047 wd:Q109607 wd:Q15661340 wd:Q2974842 } }
 OPTIONAL { ?i wdt:P31 ?type } OPTIONAL { ?art schema:about ?i; schema:isPartOf <https://en.wikipedia.org/> }
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""
rows = []
for y in range(math.floor(y0), math.ceil(y1)):
    for x in range(math.floor(x0), math.ceil(x1)):
        q = Q % (x, y, x + 1, y + 1)
        r = subprocess.run(["curl", "-s", "-m", "70", "-H", "Accept: application/sparql-results+json", "-A", "DecayAtlas/0.1 (github.com/myceliation/vap)",
                            "https://query.wikidata.org/sparql?query=" + urllib.parse.quote(q)], capture_output=True, text=True)
        try: b = json.loads(r.stdout)["results"]["bindings"]
        except Exception: print("fail", x, y, r.stdout[:120]); continue
        rows += [{k: v["value"] for k, v in e.items()} for e in b]; print(x, y, len(b), flush=True); time.sleep(1)
json.dump(rows, open("raw/wikidata/decay.json", "w")); print("rows", len(rows), "items", len({r["i"] for r in rows}))
