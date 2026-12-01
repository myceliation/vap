#!/usr/bin/env python3
"""Historic photos, postcards, maps and records for mapped places, from the Digital Public Library of America (DPLA)
and the Smithsonian Open Access collections. Runs on this PC with the keys in Documents\\Claude\\api-keys.json;
the keys never leave this machine, and only titles and links go into the map data.

  python history_links.py run [--max 3000]   harvest app step "Historic records"; resumable, best places first
  python history_links.py apply SITES.json   build step: adds a "Historic records" line to each matched place

A record counts only when its title contains the place's distinctive name words and the record mentions the same
state (or county). Matches are hints: an archive photo titled with the same name can show a different building.
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keys import key
HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, "history"); os.makedirs(D, exist_ok=True)
UA = {"User-Agent": "decay-atlas/1.0 (myceliation.github.io/vap)"}
ST = {"NJ": "New Jersey", "NY": "New York", "PA": "Pennsylvania", "DE": "Delaware", "MD": "Maryland", "DC": "District of Columbia", "CT": "Connecticut", "RI": "Rhode Island",
      "MA": "Massachusetts", "VT": "Vermont", "NH": "New Hampshire", "ME": "Maine", "QC": "Quebec", "NB": "New Brunswick", "NS": "Nova Scotia", "PE": "Prince Edward Island"}
STOP = {"the", "and", "of", "at", "former", "old", "abandoned", "closed", "site", "inc", "llc", "company", "co", "new", "north", "south", "east", "west", "saint", "county"}
toks = lambda s: [t for t in re.findall(r"[a-z0-9]+", s.lower()) if len(t) > 2 and t not in STOP]
def get(u, h={}):
    for t in range(3):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={**UA, **h}), timeout=60))
        except urllib.error.HTTPError as e:
            if e.code in (400, 404): return {}
            time.sleep(5 * (t + 1))
        except Exception: time.sleep(5 * (t + 1))
    return {}
def ok(name, county, st, title, where):
    nt = toks(name); tt = set(toks(title)); w = (where + " " + title).lower()
    return nt and all(t in tt for t in nt) and (ST.get(st, "~").lower() in w or f", {st.lower()}" in w or (county and county.lower().replace(" county", "") in w))
def dpla(k, name, county, st):
    d = get("https://api.dp.la/v2/items?" + urllib.parse.urlencode({"q": f'"{name}"', "page_size": 10, "api_key": k,
            "fields": "sourceResource.title,sourceResource.spatial,sourceResource.date,sourceResource.description,isShownAt,dataProvider"}))
    out = []
    for r in d.get("docs", []):
        t = r.get("sourceResource.title"); t = t[0] if isinstance(t, list) else t or ""
        sp = r.get("sourceResource.spatial") or []; where = json.dumps(sp) + " " + json.dumps(r.get("sourceResource.description") or "")[:400]
        if ok(name, county, st, t, where):
            dt = r.get("sourceResource.date"); dt = (dt[0] if isinstance(dt, list) else dt or {}).get("displayDate", "") if isinstance(dt, (dict, list)) else ""
            prov = r.get("dataProvider"); prov = (prov[0] if isinstance(prov, list) else prov) or {}; prov = prov.get("name", "") if isinstance(prov, dict) else str(prov)
            out.append({"t": t[:140], "y": str(dt)[:20], "u": r.get("isShownAt", ""), "s": prov or "DPLA"})
    return out[:3]
def smithsonian(k, name, county, st):
    d = get("https://api.si.edu/openaccess/api/v1.0/search?" + urllib.parse.urlencode({"q": f'"{name}" AND "{ST.get(st, st)}"', "rows": 10, "api_key": k}))
    out = []
    for r in (d.get("response") or {}).get("rows", []):
        t = r.get("title", ""); c = r.get("content") or {}; where = json.dumps(c.get("indexedStructured", {}).get("geoLocation", "")) + json.dumps(c.get("freetext", {}).get("place", ""))
        if ok(name, county, st, t, where):
            u = ((c.get("descriptiveNonRepeating") or {}).get("record_link")) or ""
            out.append({"t": t[:140], "y": "", "u": u, "s": "Smithsonian " + r.get("unitCode", "")})
    return out[:2]
def run(outdir=None, log=print, stop=lambda: False, most=3000):
    T = json.load(open(os.path.join(D, "targets.json"))); rp = os.path.join(D, "results.json")
    R = json.load(open(rp)) if os.path.exists(rp) else {}
    kd, ks = key("DPLA_KEY"), key("SI_KEY") or key("DATA_GOV_KEY")
    todo = [t for t in T if t[0] not in R][:most]; log(f"Historic records: {len(todo)} places this run ({len(R)} done before, {len(T)} in all)")
    def one(t):
        i, n, county, st, a, o = t
        if stop(): return i, None
        res = (dpla(kd, n, county, st) if kd else []) + (smithsonian(ks, n, county, st) if ks else [])
        time.sleep(1); return i, res
    done = 0
    with ThreadPoolExecutor(2) as ex:
        for i, res in ex.map(one, todo):
            if res is None: break
            R[i] = res; done += 1
            if done % 100 == 0: json.dump(R, open(rp, "w")); log(f"  historic records {done}/{len(todo)}; {sum(1 for v in R.values() if v)} places with records")
    json.dump(R, open(rp, "w")); log(f"Historic records: {sum(1 for v in R.values() if v)} of {len(R)} checked places have records")
def apply(paths):
    rp = os.path.join(D, "results.json")
    if not os.path.exists(rp): rp = "raw/history/results.json"
    if not os.path.exists(rp): print("no history results yet"); return
    R = json.load(open(rp))
    for p in paths:
        d = json.load(open(p)); n = 0
        for s in d["sites"]:
            r = R.get(s["i"])
            if r:
                s.setdefault("x", {})["Historic records"] = " · ".join(f"{x['t']}{' (' + x['y'] + ')' if x['y'] else ''}, {x['s']}: {x['u']}" for x in r[:3]); n += 1
        json.dump(d, open(p, "w"), separators=(",", ":"), ensure_ascii=False); print(p, "historic records added:", n)
if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "apply": apply(a[1:])
    else: run(most=int(a[a.index("--max") + 1]) if "--max" in a else 3000)
