"""Closed public schools, closed hospitals and closed nursing homes in the US part of the map.

Schools: NCES Common Core of Data school directory, through the Urban Institute Education Data API (no key).
  Every school reported as closed (status 2) or inactive (status 6) in any year from 1998 on, with NCES coordinates.
  A closed school is dropped when an open school is listed at the same street address in the latest year
  (the building is still a school) or when it reopened later.
Hospitals: CMS Provider of Services file (hospitals, including psychiatric, long-term, rehabilitation and children's
  hospitals). A hospital whose Medicare certification ended is kept unless an active hospital is certified at the same
  address (a change of owner or a merger, not a closure). Addresses are geocoded with the Census batch geocoder.
Output: raw/facilities.json for add_status.py (core) and ne_regions.py (Northeast)."""
import csv, io, json, os, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
UA = {"User-Agent": "decay-atlas/1.0"}
ST = {"NJ": 34, "NY": 36, "PA": 42, "DE": 10, "MD": 24, "DC": 11, "CT": 9, "RI": 44, "MA": 25, "VT": 50, "NH": 33, "ME": 23}
API = "https://educationdata.urban.org/api/v1/schools/ccd/directory/{y}/?fips={f}&school_status={s}"
LEVEL = {1: "primary school", 2: "middle school", 3: "high school", 4: "school", -2: "school", 0: "pre-K school"}


def norm(a): return re.sub(r"\W+", " ", (a or "").upper()).replace(" STREET", " ST").replace(" AVENUE", " AVE").replace(" ROAD", " RD").strip()


def get(u):
    out = []
    while u:
        for i in range(4):
            try: d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120)); break
            except Exception as e: print("retry", u[-60:], e, flush=True); time.sleep(5 * (i + 1)); d = {}
        out += d.get("results", []); u = d.get("next")
    return out


out = []
# ---- schools
years = list(range(1998, 2024))
jobs = [(y, f, s) for y in years for f in ST.values() for s in (2, 6, 1, 8)]
with ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(lambda j: (j, get(API.format(y=j[0], f=j[1], s=j[2]))), jobs))
last_open = {}; reopened = set(); latest = max(y for (y, f, s), r in res if r)
for (y, f, s), rows in res:
    for r in rows:
        if s in (1, 8): last_open[r["ncessch"]] = max(last_open.get(r["ncessch"], 0), y)
open_addr = {(norm(r["street_location"]), (r["city_location"] or "").upper()) for (y, f, s), rows in res if s in (1, 8) and y == latest for r in rows}
closed = {}
for (y, f, s), rows in res:
    if s not in (2, 6): continue
    for r in rows:
        if r["ncessch"] in closed and closed[r["ncessch"]]["year"] >= y: continue
        closed[r["ncessch"]] = {**r, "year": y}
ns = 0
for k, r in closed.items():
    if last_open.get(k, 0) > r["year"]: continue  # reported open again later
    if (norm(r["street_location"]), (r["city_location"] or "").upper()) in open_addr: continue
    if not r.get("latitude") or not r.get("longitude") or abs(r["latitude"]) < 1: continue
    out.append({"src": "nces", "id": "nces" + k, "lat": r["latitude"], "lon": r["longitude"], "kind": "school",
                "name": (r["school_name"] or "").title(), "life": "closed",
                "tags": {"Reported": f"{'closed' if r['school_status'] == 2 else 'inactive'} in the {r['year']}-{r['year'] + 1} school year",
                         "Type": ("charter " if r.get("charter") == 1 else "") + LEVEL.get(r.get("school_level"), "school"),
                         "Address": f"{(r['street_location'] or '').title()}, {(r['city_location'] or '').title()}, {r['state_location']}"},
                "link": f"https://nces.ed.gov/ccd/schoolsearch/school_detail.asp?ID={k}"}); ns += 1
print("closed public schools kept", ns, "of", len(closed), flush=True)

# ---- hospitals
P = "raw/cms/pos.csv"
try:  # newest Provider of Services file (hospitals) from the CMS catalogue
    cat = json.load(urllib.request.urlopen(urllib.request.Request("https://data.cms.gov/data.json", headers=UA), timeout=120))
    ds = [d for d in cat["dataset"] if d["title"].startswith("Provider of Services File - Quality Improvement and Evaluation System")]
    url = [x["downloadURL"] for x in sorted(ds, key=lambda d: d["title"])[-1]["distribution"] if x.get("mediaType") == "text/csv"][0]
    os.makedirs("raw/cms", exist_ok=True); urllib.request.urlretrieve(url, P)
except Exception as e:
    print("CMS download failed, using the last copy:", e)
if os.path.exists(P):
    R = [x for x in csv.DictReader(open(P, encoding="latin-1")) if x["STATE_CD"] in ST]
    active = {(norm(x["ST_ADR"]), x["CITY_NAME"].upper()) for x in R if x["PGM_TRMNTN_CD"] == "00"}
    SUB = {"01": "short-term hospital", "02": "long-term care hospital", "04": "psychiatric hospital", "05": "rehabilitation hospital", "06": "children's hospital",
           "11": "psychiatric unit", "20": "critical access hospital"}
    TERM = {"01": "voluntary closure or merger", "02": "voluntary withdrawal", "03": "voluntary, risk of involuntary", "04": "voluntary, other reason",
            "05": "involuntary: did not meet conditions", "06": "involuntary: did not meet agreement", "07": "other"}
    gone = [x for x in R if x["PGM_TRMNTN_CD"] != "00" and (norm(x["ST_ADR"]), x["CITY_NAME"].upper()) not in active]
    seen = {}
    for x in gone:  # one row per address, latest end date
        k = (norm(x["ST_ADR"]), x["CITY_NAME"].upper())
        if k not in seen or x["TRMNTN_EXPRTN_DT"] > seen[k]["TRMNTN_EXPRTN_DT"]: seen[k] = x
    gone = list(seen.values())
    # Census batch geocoder, up to 10,000 addresses per request
    buf = io.StringIO(); w = csv.writer(buf)
    for i, x in enumerate(gone): w.writerow([i, x["ST_ADR"], x["CITY_NAME"], x["STATE_CD"], x["ZIP_CD"][:5]])
    body = buf.getvalue().encode()
    bd = "----atlas"; data = (f"--{bd}\r\nContent-Disposition: form-data; name=\"benchmark\"\r\n\r\nPublic_AR_Current\r\n"
                              f"--{bd}\r\nContent-Disposition: form-data; name=\"addressFile\"; filename=\"a.csv\"\r\nContent-Type: text/csv\r\n\r\n").encode() + body + f"\r\n--{bd}--\r\n".encode()
    req = urllib.request.Request("https://geocoding.geo.census.gov/geocoder/locations/addressbatch", data=data, headers={**UA, "Content-Type": f"multipart/form-data; boundary={bd}"})
    txt = urllib.request.urlopen(req, timeout=600).read().decode("latin-1")
    geo = {}
    for row in csv.reader(io.StringIO(txt)):
        if len(row) > 5 and row[2] == "Match":
            lon, lat = map(float, row[5].split(",")); geo[int(row[0])] = (lat, lon)
    nh = 0
    for i, x in enumerate(gone):
        if i not in geo: continue
        dt = x["TRMNTN_EXPRTN_DT"]; yr = dt[:4]
        out.append({"src": "cms", "id": "cms" + x["PRVDR_NUM"], "lat": round(geo[i][0], 6), "lon": round(geo[i][1], 6), "kind": "hospital",
                    "name": x["FAC_NAME"].title(), "life": "closed",
                    "tags": {"Type": SUB.get(x["PRVDR_CTGRY_SBTYP_CD"], "hospital"), "Medicare certification ended": f"{dt[:4]}-{dt[4:6]}-{dt[6:8]}" if len(dt) == 8 else dt,
                             "Reason": TERM.get(x["PGM_TRMNTN_CD"], x["PGM_TRMNTN_CD"]), "Address": f"{x['ST_ADR'].title()}, {x['CITY_NAME'].title()}, {x['STATE_CD']}"},
                    "link": "https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/provider-of-services-file-hospital-non-hospital-facilities"}); nh += 1
    print("closed hospitals kept", nh, "of", len(gone), "terminated addresses", flush=True)
# ---- nursing homes: CMS Provider of Services file (iQIES), provider type 20 = skilled nursing and nursing facilities.
# A nursing home whose Medicare/Medicaid certification ended is kept unless any certified provider is active at the
# same address (homes often change owner and number but stay open). Group homes (type 8) are left out: they are homes.
P2 = "raw/cms/pos_iqies.csv"
try:
    cat = json.load(urllib.request.urlopen(urllib.request.Request("https://data.cms.gov/data.json", headers=UA), timeout=120))
    ds = [d for d in cat["dataset"] if d["title"].startswith("Provider of Services File - Internet Quality Improvement")]
    url = [x["downloadURL"] for x in sorted(ds, key=lambda d: d["title"])[-1]["distribution"] if x.get("mediaType") == "text/csv"][0]
    os.makedirs("raw/cms", exist_ok=True); urllib.request.urlretrieve(url, P2)
except Exception as e:
    print("CMS iQIES download failed, using the last copy:", e)
if os.path.exists(P2):
    R = [x for x in csv.DictReader(open(P2, encoding="latin-1")) if x["state_cd"] in ST]
    act = {(norm(x["st_adr"]), x["city_name"].upper()) for x in R if x["pgm_trmntn_cd"].strip() == "00"}
    seen = {}
    for x in R:
        if x["prvdr_type_id"] != "20" or x["pgm_trmntn_cd"].strip() == "00": continue
        k = (norm(x["st_adr"]), x["city_name"].upper())
        if k in act: continue
        if k not in seen or x["trmntn_exprtn_dt"] > seen[k]["trmntn_exprtn_dt"]: seen[k] = x
    gone = list(seen.values())
    buf = io.StringIO(); w = csv.writer(buf)
    for i, x in enumerate(gone): w.writerow([i, x["st_adr"], x["city_name"], x["state_cd"], x["zip_cd"][:5]])
    bd = "----atlas"; data = (f"--{bd}\r\nContent-Disposition: form-data; name=\"benchmark\"\r\n\r\nPublic_AR_Current\r\n"
                              f"--{bd}\r\nContent-Disposition: form-data; name=\"addressFile\"; filename=\"a.csv\"\r\nContent-Type: text/csv\r\n\r\n").encode() + buf.getvalue().encode() + f"\r\n--{bd}--\r\n".encode()
    geo = {}
    try:
        txt = urllib.request.urlopen(urllib.request.Request("https://geocoding.geo.census.gov/geocoder/locations/addressbatch", data=data,
                                     headers={**UA, "Content-Type": f"multipart/form-data; boundary={bd}"}), timeout=600).read().decode("latin-1")
        for row in csv.reader(io.StringIO(txt)):
            if len(row) > 5 and row[2] == "Match":
                lon, lat = map(float, row[5].split(",")); geo[int(row[0])] = (lat, lon)
    except Exception as e:
        print("nursing homes: geocoding failed:", e)
    nn = 0
    for i, x in enumerate(gone):
        if i not in geo: continue
        dt = x["trmntn_exprtn_dt"]
        out.append({"src": "cms", "id": "cms" + x["prvdr_num"], "lat": round(geo[i][0], 6), "lon": round(geo[i][1], 6), "kind": "nursing home",
                    "name": x["fac_name"].title(), "life": "closed",
                    "tags": {"Type": "nursing home", "Medicare certification ended": f"{dt[:4]}-{dt[4:6]}-{dt[6:8]}" if len(dt) == 8 else dt,
                             "Beds": x.get("bed_cnt", "").strip(), "Address": f"{x['st_adr'].title()}, {x['city_name'].title()}, {x['state_cd']}"},
                    "link": "https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/provider-of-services-file-internet-quality-improvement-and-evaluation-system"}); nn += 1
    print("closed nursing homes kept", nn, "of", len(gone), "ended certifications", flush=True)
json.dump(out, open("raw/facilities.json", "w"))
