"""Closed bank branches, former civic buildings (police and fire stations, town halls, courthouses, post offices,
libraries, prisons), closed lodges and clubs, and abandoned tunnels, for the whole map area.

Sources
  - FDIC BankFind history API: brick-and-mortar branch closings since 2019, with the FDIC's own coordinates.
    A closing is dropped when any bank runs a branch at the same address today (the building was reused).
  - OpenStreetMap (Overpass): features tagged disused, abandoned or was: for police, fire_station, townhall,
    courthouse, post_office, library, prison, bank, social_centre, social_club, community_centre and club=*;
    tunnels on abandoned, disused or razed railways and abandoned roads.
Active police, military or other weapons storage is not mapped.
Output: raw/civic.json for add_status.py (core) and ne_regions.py (Northeast)."""
import json, re, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
UA = {"User-Agent": "decay-atlas/1.0 (https://myceliation.github.io/vap/)"}
STATES = ["NJ", "NY", "PA", "DE", "MD", "DC", "CT", "RI", "MA", "VT", "NH", "ME"]
out = []


def getj(u, t=60):
    for i in range(4):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t))
        except Exception as e: print("retry", u[:90], e, flush=True); time.sleep(10 * (i + 1))
    return {}


def norm(a): return re.sub(r"\W+", " ", (a or "").upper()).replace(" STREET", " ST").replace(" AVENUE", " AVE").replace(" ROAD", " RD").strip()


# ---- FDIC branch closings
for st in STATES:
    cur = set(); off = 0
    while True:
        d = getj(f"https://api.fdic.gov/banks/locations?filters=STALP:{st}&fields=ADDRESS,CITY&limit=10000&offset={off}")
        rows = d.get("data", []); cur |= {(norm(r["data"].get("ADDRESS")), (r["data"].get("CITY") or "").upper()) for r in rows}
        off += 10000
        if len(rows) < 10000: break
    n = 0; off = 0
    while True:
        q = urllib.parse.quote(f'OFF_PSTALP:{st} AND CHANGECODE:721 AND EFFDATE:["2019-01-01" TO *]')
        d = getj(f"https://api.fdic.gov/banks/history?filters={q}&limit=10000&offset={off}&sort_by=EFFDATE&sort_order=DESC")
        rows = d.get("data", [])
        for r in rows:
            r = r["data"]
            if "BRICK AND MORTAR" not in (r.get("OFF_SERVTYPE_DESC") or "") or not r.get("OFF_LATITUDE"): continue
            if (norm(r.get("OFF_PADDR")), (r.get("OFF_PCITY") or "").upper()) in cur: continue
            out.append({"src": "fdic", "id": f"fdic{r.get('OFF_NUM')}_{r.get('CERT', '')}_{r['EFFDATE'][:10]}", "lat": round(r["OFF_LATITUDE"], 6), "lon": round(r["OFF_LONGITUDE"], 6),
                        "kind": "bank", "life": "closed", "name": f"{(r.get('INSTNAME') or '').strip()}, {(r.get('OFF_NAME') or '').title()}",
                        "tags": {"Address": f"{(r.get('OFF_PADDR') or '').title()}, {(r.get('OFF_PCITY') or '').title()}, {st}", "Closed": r["EFFDATE"][:10]}}); n += 1
        off += 10000
        if len(rows) < 10000: break
    print("FDIC", st, n, "closed branches not reused by another bank", flush=True)

# ---- OpenStreetMap
EP = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
S0, W0, N0, E0 = 37.8, -80.6, 52.0, -59.5
CIV = "police|fire_station|townhall|courthouse|post_office|library|prison|bank|social_centre|social_club|community_centre"


def Q(b):
    p = []
    for k in ("disused", "abandoned", "was"):
        p += [f'nwr["{k}:amenity"~"^({CIV})$"]', f'nwr["{k}:club"]', f'nwr["{k}:office"="government"]']
    p += [f'nwr["amenity"~"^({CIV})$"]["disused"="yes"]', f'nwr["amenity"~"^({CIV})$"]["abandoned"="yes"]', 'nwr["club"]["disused"="yes"]',
          'way["tunnel"]["railway"~"^(abandoned|disused|razed)$"]', 'way["tunnel"]["abandoned:railway"]', 'way["tunnel"]["disused:railway"]',
          'way["tunnel"]["highway"="abandoned"]', 'way["tunnel"]["abandoned:highway"]', 'way["tunnel"]["disused:highway"]', 'nwr["historic"="tunnel"]']
    return "[out:json][timeout:180];(" + "".join(f"{x}({b});" for x in p) + ");out center tags;"


def tile(b):
    for i in range(4):
        try:
            req = urllib.request.Request(EP, data=urllib.parse.urlencode({"data": Q(b)}).encode(), headers=UA)
            e = json.load(urllib.request.urlopen(req, timeout=240))["elements"]; print(b, len(e), flush=True); return e
        except Exception as ex: print("retry", b, ex, flush=True); time.sleep(20 * (i + 1))
    return []


tiles = [f"{la},{lo},{min(la + 3, N0)},{min(lo + 3, E0)}" for la in [S0 + 3 * i for i in range(5)] for lo in [W0 + 3 * j for j in range(8)] if la < N0 and lo < E0]
with ThreadPoolExecutor(max_workers=3) as ex: res = list(ex.map(tile, tiles))
seen, tun = set(), {}
for els in res:
    for e in els:
        k = (e["type"], e["id"])
        if k in seen: continue
        seen.add(k); t = e.get("tags", {})
        la, lo = (e.get("lat"), e.get("lon")) if "lat" in e else (e.get("center", {}).get("lat"), e.get("center", {}).get("lon"))
        if la is None: continue
        if "tunnel" in t or t.get("historic") == "tunnel":
            nm = t.get("tunnel:name") or t.get("name") or ""
            key = (nm or f"{round(la, 2)},{round(lo, 2)}")  # one point per named tunnel (OSM splits tunnels into several ways)
            if key in tun: continue
            rail = any("railway" in x for x in t) or t.get("railway")
            tun[key] = 1
            out.append({"src": "osm", "id": f"{e['type'][0]}{e['id']}", "lat": round(la, 6), "lon": round(lo, 6), "kind": "tunnel", "life": "abandoned",
                        "name": nm, "tags": {"Type": "railroad tunnel" if rail else "road tunnel" if any("highway" in x for x in t) else "tunnel", "Length note": t.get("length"),
                                             "Railroad": t.get("operator") or t.get("was:operator"), "Description": t.get("description")}})
            continue
        what = next((v for kk, v in t.items() if kk.endswith(":amenity") or kk == "amenity"), None) or ("club" if any(kk.endswith("club") or kk == "club" for kk in t) else "government office")
        life = next((kk.split(":")[0] for kk in t if kk.split(":")[0] in ("disused", "abandoned", "was")), None) or ("disused" if t.get("disused") == "yes" else "abandoned")
        kind = "lodge" if what in ("social_centre", "social_club", "club") else "bank" if what == "bank" else "civic"
        out.append({"src": "osm", "id": f"{e['type'][0]}{e['id']}", "lat": round(la, 6), "lon": round(lo, 6), "kind": kind, "life": life, "name": t.get("name") or t.get("old_name") or t.get("was:name") or "",
                    "tags": {"Former use": what.replace("_", " "), "Club type": t.get("club") or t.get("disused:club") or t.get("was:club"), "Description": t.get("description")}})
from collections import Counter
print("civic total", len(out), Counter(o["kind"] for o in out), flush=True)
json.dump(out, open("raw/civic.json", "w"))
