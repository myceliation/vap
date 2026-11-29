#!/usr/bin/env python3
"""Museums, historical societies, libraries, archives, galleries and other collection-holding organisations in the
Northeast whose organisation has ended: likely closed buildings that often still hold (or held) collections.

Sources (all public, free):
  - IMLS Museum Data Files, 2018 (the last federal list of US museums and related organisations, about 30,000,
    with addresses, coordinates, tax ID numbers and websites). imls.gov, retired after 2018.
  - IRS Exempt Organizations Business Master File, current, one file per state (irs.gov/pub/irs-soi/eo_XX.csv):
    every organisation the IRS still recognises as tax-exempt.
  - IRS Automatic Revocation List (apps.irs.gov/pub/epostcard/data-download-revocation.zip): organisations whose
    exemption was revoked for not filing for three years, with the date. Small societies that fold usually end here.

A candidate is
  (a) a 2018 IMLS museum whose tax ID is no longer on the current IRS list, or whose exemption was revoked; or
  (b) an organisation on the revocation list whose name marks it as collection-holding (museum, historical society,
      library, archive, heritage, preservation, gallery, collection, railroad or trolley society, etc.).
An ended organisation is not proof the building is empty: many societies merge, change tax ID, or simply stop filing,
and the IRS address is often a volunteer's home. So these are NOT put on the map as places. They are used two ways:
  - collection_leads.txt: every name is searched by search_sweep.py for news of a closing, sale or demolition; only a
    hit with an address and a status word in the same sentence reaches the map (the normal sweep rule).
  - apply: places already on the map whose name matches a candidate nearby get an "Organisation" detail listing the
    signals (for example "Tax exemption revoked 15-May-2019 for not filing").

  python scripts/fetch_lost_collections.py                  -> raw/collections/lost.json and collection_leads.txt
  python scripts/fetch_lost_collections.py apply <sites.json> ...
"""
import csv, glob, io, json, os, re, sys, time, urllib.request, zipfile

NE = ["NJ", "NY", "PA", "DE", "MD", "DC", "CT", "RI", "MA", "VT", "NH", "ME"]
OUT = "raw/collections"; os.makedirs(OUT, exist_ok=True)
IMLS_DIR = "raw/imls"; os.makedirs(IMLS_DIR, exist_ok=True)
KIND = [("historical society", r"historical (society|soc|assoc|association|commission)|history (center|centre)"),
        ("library", r"\blibrary|\blibraries|reading room|athenaeum|athenaeum"),
        ("archive", r"\barchives?\b|record(s)? (center|office)"),
        ("museum", r"\bmuseum|\bmusuem"),
        ("gallery", r"\bgaller(y|ies)\b|art (center|centre|league|guild)"),
        ("heritage or preservation group", r"heritage|preservation|restoration (society|assoc|project)|landmarks? (society|commission|trust)"),
        ("railway or trolley society", r"railroad|railway|trolley|transit (museum|society)|chapter nrhs|steam"),
        ("collection", r"collection|antique|antiquarian|genealogical|numismatic|philatelic|mineral (club|society)|herbarium|planetarium|nature center|science center|aquarium|zoo\b"),
        ("religious history group", r"(church|meeting ?house|synagogue|chapel|cemetery) (preservation|restoration|historical|association|society)")]
KRX = [(k, re.compile(rx, re.I)) for k, rx in KIND]
UA = {"User-Agent": "decay-atlas/1.0 (github.com/myceliation/vap)"}


def get(url, path):
    if not os.path.exists(path):
        print("downloading", url, flush=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(path, "wb") as f:
            f.write(r.read())
    return path


def kind_of(name):
    for k, rx in KRX:
        if rx.search(name or ""): return k
    return None


def geocode_batch(rows):
    """Census batch geocoder, 1000 addresses per request. rows: list of (id, street, city, state, zip)."""
    out = {}
    for i in range(0, len(rows), 1000):
        buf = io.StringIO(); w = csv.writer(buf)
        for r in rows[i:i + 1000]: w.writerow(r)
        body = buf.getvalue().encode()
        b = "----decayatlas"
        data = (f"--{b}\r\nContent-Disposition: form-data; name=\"benchmark\"\r\n\r\nPublic_AR_Current\r\n"
                f"--{b}\r\nContent-Disposition: form-data; name=\"addressFile\"; filename=\"a.csv\"\r\nContent-Type: text/csv\r\n\r\n").encode() + body + f"\r\n--{b}--\r\n".encode()
        req = urllib.request.Request("https://geocoding.geo.census.gov/geocoder/locations/addressbatch", data=data,
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}", **UA})
        for attempt in range(3):
            try:
                txt = urllib.request.urlopen(req, timeout=600).read().decode("utf-8", "replace"); break
            except Exception as e:
                print("geocode retry", e); time.sleep(10); txt = ""
        for r in csv.reader(io.StringIO(txt)):
            if len(r) >= 6 and r[2] == "Match":
                lon, lat = map(float, r[5].split(",")); out[r[0]] = (lat, lon, r[4])
        print(f"geocoded {min(i + 1000, len(rows))}/{len(rows)}", flush=True)
    return out


def main():
    z = get("https://www.imls.gov/sites/default/files/2018_csv_museum_data_files.zip", f"{IMLS_DIR}/mdf2018.zip")
    with zipfile.ZipFile(z) as zz: zz.extractall(IMLS_DIR)
    museums = []
    for f in glob.glob(f"{IMLS_DIR}/MuseumFile2018_*.csv"):
        for r in csv.DictReader(open(f, encoding="latin-1")):
            st = (r.get("GSTATE") or r.get("ADSTATE") or "").strip()
            if st in NE: museums.append(r)
    active = set()
    for st in NE:
        p = get(f"https://www.irs.gov/pub/irs-soi/eo_{st.lower()}.csv", f"{IMLS_DIR}/eo_{st.lower()}.csv")
        for r in csv.DictReader(open(p, encoding="latin-1")): active.add(r["EIN"].strip())
    rz = get("https://apps.irs.gov/pub/epostcard/data-download-revocation.zip", f"{IMLS_DIR}/rev.zip")
    revoked = {}
    with zipfile.ZipFile(rz) as zz:
        for line in io.TextIOWrapper(zz.open(zz.namelist()[0]), encoding="latin-1"):
            p = line.rstrip("\n").split("|")
            if len(p) < 11 or p[5] not in NE: continue
            if p[11:12] and p[11].strip(): continue  # reinstated
            revoked[p[0].strip()] = {"name": p[1].strip(), "dba": p[2].strip(), "street": p[3].strip(), "city": p[4].strip(), "state": p[5],
                                     "zip": p[6].strip()[:5], "date": p[9].strip()}
    print(f"IMLS museums in the Northeast: {len(museums)}; active exempt organisations: {len(active)}; revoked: {len(revoked)}")
    out, seen = [], set()
    for r in museums:
        ein = (r.get("EIN") or "").strip().zfill(9) if (r.get("EIN") or "").strip() else ""
        name = (r.get("COMMONNAME") or r.get("LEGALNAME") or "").strip().title()
        sig = ["Listed in the federal (IMLS) museum list of 2018"]
        if ein and ein in revoked: sig.append(f"Tax exemption revoked {revoked[ein]['date'].title()} for not filing")
        elif ein and ein not in active: sig.append("No longer on the IRS list of tax-exempt organisations (November 2026)")
        else: continue  # still active, or no tax ID to check
        try: la, lo = float(r["LATITUDE"]), float(r["LONGITUDE"])
        except ValueError: la = lo = None
        key = ein or name
        if key in seen: continue
        seen.add(key)
        out.append({"id": "col" + (ein or re.sub(r"\W", "", name)[:20]), "name": name, "kind": kind_of(name) or "museum",
                    "discipline": (r.get("DISCIPLINE") or r.get("DISCIPL") or "").strip(),
                    "street": (r.get("GSTREET") or r.get("ADSTREET") or "").strip().title(), "city": (r.get("GCITY") or r.get("ADCITY") or "").strip().title(),
                    "state": (r.get("GSTATE") or r.get("ADSTATE")).strip(), "zip": (r.get("GZIP5") or r.get("ADZIP5") or "").strip(),
                    "lat": la, "lon": lo, "ein": ein, "web": (r.get("WEBURL") or "").strip().lower(), "signals": sig})
    for ein, v in revoked.items():
        if ein in seen: continue
        k = kind_of(v["name"]) or kind_of(v["dba"])
        if not k or re.match(r"(?i)friends of", v["name"]): continue  # a support group, not the institution
        seen.add(ein)
        out.append({"id": "col" + ein, "name": (v["dba"] or v["name"]).title(), "kind": k, "discipline": "", "street": v["street"].title(),
                    "city": v["city"].title(), "state": v["state"], "zip": v["zip"], "lat": None, "lon": None, "ein": ein, "web": "",
                    "signals": [f"Tax exemption revoked {v['date'].title()} for not filing"]})
    need = [(o["id"], o["street"], o["city"], o["state"], o["zip"]) for o in out if o["lat"] is None and o["street"] and not re.match(r"(?i)p\.?\s*o\.?\s*box", o["street"])]
    g = geocode_batch(need) if need else {}
    for o in out:
        if o["lat"] is None and o["id"] in g:
            o["lat"], o["lon"], o["matched"] = g[o["id"]]
    out = [o for o in out if not re.match(r"(?i)friends of", o["name"])]
    keep = [o for o in out if o["lat"] is not None]
    json.dump({"made": time.strftime("%Y-%m-%d"), "places": keep}, open(f"{OUT}/lost.json", "w"), indent=0)
    # Leads for the search sweep: the name, town and state of every candidate. These are searched by name for news
    # of a closing, sale or demolition; only a hit with an address and a status word reaches the map.
    with open(f"{OUT}/collection_leads.txt", "w", encoding="utf-8") as f:
        f.write("# name|town|state  (made by scripts/fetch_lost_collections.py; read by search_sweep.py)\n")
        for o in out: f.write(f"{o['name']}|{o['city']}|{o['state']}\n")
    from collections import Counter
    print(f"lost collections: {len(keep)} located of {len(out)} candidates;", Counter(o["kind"] for o in keep).most_common())


def apply(paths):
    import math
    L = json.load(open(f"{OUT}/lost.json"))["places"]
    norm = lambda t: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (t or "").lower().replace(" inc", ""))).strip()
    by = {}
    for o in L: by.setdefault(norm(o["name"]), []).append(o)
    for p in paths:
        d = json.load(open(p)); n = 0
        for s in d["sites"]:
            for o in by.get(norm(s.get("n")), []):
                if math.hypot(s["a"] - o["lat"], (s["o"] - o["lon"]) * 0.76) < 0.01:
                    s.setdefault("x", {})["Organisation"] = "; ".join(o["signals"]); n += 1; break
        json.dump(d, open(p, "w"), separators=(",", ":"), ensure_ascii=False)
        print(f"lost collections: {n} places on the map matched in {p}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["apply"]: apply(sys.argv[2:])
    else: main()
