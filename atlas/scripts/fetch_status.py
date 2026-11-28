"""City records of vacant, condemned and soon-to-be-demolished buildings, and tax-foreclosure (in rem) properties.
Owner names are not kept. Writes raw/status.json: [{lat, lon, kind, addr, date, detail, city, src}].

  Philadelphia (OpenDataPhilly, L&I): imminently dangerous and unsafe structures; demolition permits issued, not completed
  New York City (NYC Open Data, DOB permit issuance): demolition permits issued since 2025
  Pittsburgh (WPRDC): condemned and dead-end properties
  Baltimore (Open Baltimore, DHCD): vacant building notices on private property; vacant buildings and lots in the in rem
            (tax foreclosure) program"""
import csv, io, json, time, urllib.parse, urllib.request
UA = {"User-Agent": "DecayAtlas/0.1 (github.com/myceliation/vap)"}
def get(u, tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read()
        except Exception: time.sleep(5 * (k + 1))
    return b""
out = []
def carto(sql): return json.loads(get("https://phl.carto.com/api/v2/sql?" + urllib.parse.urlencode({"q": sql})) or b'{"rows":[]}')["rows"]
for t, kind, what in (("li_imm_dang", "demolition", "Imminently dangerous structure (L&I); the city usually demolishes these within months"),
                      ("li_unsafe", "condemned", "Unsafe structure violation (L&I)")):
    for r in carto(f"SELECT ST_Y(the_geom) lat, ST_X(the_geom) lon, address, violationdate, caseresolutiondate FROM {t} WHERE the_geom IS NOT NULL AND caseresolutiondate IS NULL"):
        out.append({"lat": r["lat"], "lon": r["lon"], "kind": kind, "addr": (r["address"] or "").title() + ", Philadelphia", "date": (r["violationdate"] or "")[:10],
                    "detail": what, "city": "Philadelphia", "src": "https://opendataphilly.org/datasets/licenses-and-inspections-unsafe-violations/"})
for r in carto("SELECT ST_Y(the_geom) lat, ST_X(the_geom) lon, address, start_date, typeofwork, city_demo FROM demolitions WHERE the_geom IS NOT NULL AND status='ISSUED'"):
    out.append({"lat": r["lat"], "lon": r["lon"], "kind": "demolition", "addr": (r["address"] or "").title() + ", Philadelphia", "date": (r["start_date"] or "")[:10],
                "detail": ("City-ordered demolition" if r["city_demo"] == "YES" else "Demolition permit") + f" issued ({(r['typeofwork'] or '').lower()})",
                "city": "Philadelphia", "src": "https://opendataphilly.org/datasets/building-demolitions/"})
print("Philadelphia", len(out), flush=True)
n0 = len(out); off = 0
while True:
    q = urllib.parse.urlencode({"$where": "permit_type='DM' AND (issuance_date like '%/2025' OR issuance_date like '%/2026') AND gis_latitude IS NOT NULL",
                                "$select": "house__,street_name,borough,gis_latitude,gis_longitude,issuance_date,expiration_date,job_type,permit_status",
                                "$limit": 50000, "$offset": off})
    rows = json.loads(get("https://data.cityofnewyork.us/resource/ipu4-2q9a.json?" + q) or b"[]")
    if isinstance(rows, dict): print("NYC:", rows.get("message")); rows = []
    for r in rows:
        try: lat, lon = float(r["gis_latitude"]), float(r["gis_longitude"])
        except (KeyError, ValueError): continue
        out.append({"lat": lat, "lon": lon, "kind": "demolition", "addr": f"{r.get('house__','')} {r.get('street_name','')}".strip().title() + ", " + (r.get("borough") or "").title(),
                    "date": (r.get("issuance_date") or "")[:10], "detail": f"Demolition permit issued (DOB), expires {(r.get('expiration_date') or '')[:10]}",
                    "city": "New York", "src": "https://data.cityofnewyork.us/Housing-Development/DOB-Permit-Issuance/ipu4-2q9a"})
    if len(rows) < 50000: break
    off += 50000
print("New York City", len(out) - n0, flush=True)
n0 = len(out)
for r in csv.DictReader(io.StringIO(get("https://data.wprdc.org/datastore/dump/0a963f26-eb4b-4325-bbbc-3ddf6a871410").decode("utf-8", "replace"))):
    try: lat, lon = float(r["latitude"]), float(r["longitude"])
    except (KeyError, ValueError): continue
    if (r.get("inspection_status") or "").lower() != "active": continue
    out.append({"lat": lat, "lon": lon, "kind": "condemned", "addr": r.get("address", ""), "date": r.get("create_date", ""),
                "detail": "Condemned or dead-end property (City of Pittsburgh)", "city": "Pittsburgh", "src": "https://data.wprdc.org/dataset/condemned-properties"})
print("Pittsburgh", len(out) - n0, flush=True)
B = "https://services1.arcgis.com/UWYHeuuJISiGmgXx/arcgis/rest/services/"
for svc, kind, what, af in (("Private_VBNs_20251016", "vacant", "Vacant building notice on a privately owned building (Baltimore DHCD)", "PROPERTY_ADDRESS"),
                            ("In_Rem_VBNs_and_Lots_Citywide_WFL1", "inrem", "In the city's in rem tax-foreclosure program: taxes owed exceed the property's value, so it did not sell at tax sale", "USER_PROPERTY_ADDRESS")):
    n0 = len(out); offs = 0
    while True:
        q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "outSR": 4326, "returnGeometry": "true", "f": "json",
                                    "resultOffset": offs, "resultRecordCount": 2000})
        d = json.loads(get(B + svc + "/FeatureServer/0/query?" + q) or b"{}")
        fs = d.get("features", [])
        for f in fs:
            g = f.get("geometry") or {}; a = f["attributes"]
            if g.get("y") is None: continue
            hl = (a.get("HOUSE_LOT") or a.get("USER_HOUSE_LOT") or "").strip()
            if kind == "inrem" and hl != "H": continue  # buildings only, not empty lots
            out.append({"lat": g["y"], "lon": g["x"], "kind": kind, "addr": " ".join((a.get(af) or "").split()).title().lstrip("0") + ", Baltimore",
                        "date": "", "detail": what, "city": "Baltimore", "src": "https://data.baltimorecity.gov/"})
        offs += len(fs)
        if not fs or not d.get("exceededTransferLimit"): break
    print("Baltimore", svc, len(out) - n0, flush=True)
json.dump(out, open("raw/status.json", "w"))
print("total", len(out))
