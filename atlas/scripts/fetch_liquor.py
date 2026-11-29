#!/usr/bin/env python3
"""Closed bars, nightclubs, cabarets and other on-premises liquor sites from New York State Liquor Authority open data.

  python scripts/fetch_liquor.py          -> raw/liquor/ny_closed.json

Reads two public datasets on data.ny.gov (no key needed; a Socrata app token is optional):
  6dg3-2z7i  Current SLA inactive licenses (licenses that were surrendered)
  9s3h-dpkz  Current SLA active licenses
A surrendered license is kept only for premises types that are usually a whole building or a stand-alone room
(cabaret, night club, tavern, bottle club, club, catering hall, hotel, bowling, theatre, golf club, and restaurants
whose trade name says bar, tavern, pub, inn, lounge or saloon), and only when no license is active at the same
street address now. A surrendered license means the licensee gave it up; the building may hold a new business
under another name. Only the trade name ("doing business as") is kept. Owner and company names are left out.
Not yet checked whether New Jersey, Pennsylvania or the New England states publish an equivalent.
"""
import json, os, re, time, urllib.parse, urllib.request
BASE = "https://data.ny.gov/resource/"
UA = {"User-Agent": "decay-atlas/1.0 (myceliation.github.io/vap)"}
KEEP = re.compile(r"^(Cabaret|Night Club|Tavern|Bottle Club|Club|Summer Club|Catering Establishment|Hotel|Summer Hotel|Bowling|Legitimate theatre|Golf Club|Golf Venue|Restaurant Brewer)", re.I)
BARNAME = re.compile(r"\b(bar|tavern|pub|inn|lounge|saloon|tap ?room|tap house|cabaret|club|disco|go[- ]?go|gentlemen|night|grill|roadhouse|rathskeller|beer garden|cafe)\b", re.I)

def pages(ds, where, select):
    off, out = 0, []
    while True:
        q = urllib.parse.urlencode({"$where": where, "$select": select, "$limit": 50000, "$offset": off, "$order": ":id"})
        for t in range(4):
            try: rows = json.load(urllib.request.urlopen(urllib.request.Request(BASE + ds + ".json?" + q, headers=UA), timeout=180)); break
            except Exception as e: print("  retry", ds, e); time.sleep(10 * (t + 1))
        else: raise SystemExit("data.ny.gov not reachable")
        out += rows; off += len(rows)
        if len(rows) < 50000: return out

def addr_key(a, city): return re.sub(r"[^A-Z0-9]", "", (a or "").upper().replace("STREET", "ST").replace("AVENUE", "AVE").replace("ROAD", "RD")) + "|" + (city or "").upper().strip()

act = pages("9s3h-dpkz", "1=1", "actualaddressofpremises,city")
live = {addr_key(r.get("actualaddressofpremises"), r.get("city")) for r in act}
ina = pages("6dg3-2z7i", "1=1", "license_permit_id,description,dba,actual_address_of_premises,city,premises_county,zip_code,original_issue_date,expiration_date,georeference")
out = []
for r in ina:
    d, dba = r.get("description") or "", (r.get("dba") or "").strip()
    if not (KEEP.match(d) or (d == "Restaurant" and BARNAME.search(dba))): continue
    g = (r.get("georeference") or {}).get("coordinates")
    if not g: continue
    k = addr_key(r.get("actual_address_of_premises"), r.get("city"))
    if k in live: continue
    out.append({"id": r["license_permit_id"], "type": d, "name": dba.title(), "addr": (r.get("actual_address_of_premises") or "").title(), "city": (r.get("city") or "").title(),
                "county": r.get("premises_county"), "lon": g[0], "lat": g[1], "first": (r.get("original_issue_date") or "")[:4], "expired": (r.get("expiration_date") or "")[:10]})
os.makedirs("raw/liquor", exist_ok=True)
json.dump({"source": "https://data.ny.gov/d/6dg3-2z7i", "fetched": time.strftime("%Y-%m-%d"), "rows": out}, open("raw/liquor/ny_closed.json", "w"))
from collections import Counter
print("NY surrendered on-premises licenses with no active license at the address:", len(out), Counter(x["type"] for x in out).most_common(12))
