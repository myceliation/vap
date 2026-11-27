"""Build atlas data/vap.json from the VAP property records plus NJGIN parcel details (positions for unplaced records, tax fields, larger-house flag).
Owner names are deliberately left out."""
import csv, json, re, statistics, os
from collections import defaultdict
VAP = os.environ.get("VAP_CSV", "/home/claude/myceliation/vap/data/properties.csv")
P = json.load(open("raw/vapparcel/parcels.json")); A = json.load(open("raw/vapparcel/addr.json")) if os.path.exists("raw/vapparcel/addr.json") else {}
rows = list(csv.DictReader(open(VAP)))
def norm(v):
    v = (v or "").strip()
    try: f = float(v); return str(int(f)) if f == int(f) else ("%g" % f)
    except ValueError: return v.upper()
def clean(a): return re.sub(r"\s+", " ", re.sub(r"\b(STE|SUITE|UNIT|APT|#)\s*\S+", "", a.upper()).replace(".", "").strip(" ,"))
recs = []; med = defaultdict(list)
for r in rows:
    pin = (f"{r['muni_code']}_{norm(r['block'])}_{norm(r['lot'])}" + (f"_{r['qualifier'].strip().upper()}" if r["qualifier"].strip() else "")) if r["muni_code"] and r["block"] and r["lot"] else None
    p = P.get(pin) if pin else None; via = "parcel"
    if not p and not r.get("lat"):
        hit = A.get(f"{r['muni_code']}|{clean(r['address'] or '')}")
        if hit: p = hit[0]; via = "address"
    recs.append((r, p, via))
    if p and p.get("PROP_CLASS") == "2" and p.get("IMPRVT_VAL"): med[r["municipality"]].append(p["IMPRVT_VAL"])
M = {k: statistics.median(v) for k, v in med.items() if len(v) >= 5}
CLS = {"1": "Vacant land", "2": "Residential", "3A": "Farm (house)", "3B": "Farmland", "4A": "Commercial", "4B": "Industrial", "4C": "Apartments",
       "15A": "Public school", "15B": "Other school", "15C": "Public property", "15D": "Church or charity", "15E": "Cemetery", "15F": "Other exempt"}
out = []; newly = 0; big_n = 0
for r, p, via in recs:
    if r.get("lat"): lat, lon, how = float(r["lat"]), float(r["lon"]), r["geocode_method"]
    elif p and p.get("lat"): lat, lon, how = p["lat"], p["lon"], "njgin_parcel_" + via; newly += 1
    else: continue
    big = 0; tax = {}
    if p:
        if p.get("PROP_CLASS") == "2":
            bd = (p.get("BLDG_DESC") or "").replace(" ", "")
            m = re.match(r"(\d)(?:1/2)?S|(\d)(?=F|-)", bd); st = int(m.group(1) or m.group(2)) if m else 0
            iv = p.get("IMPRVT_VAL") or 0; md = M.get(r["municipality"])
            if st >= 3 or (md and iv >= 2 * md and iv >= 300000): big = 1; big_n += 1
        tax = {"Class": CLS.get(p.get("PROP_CLASS") or "", p.get("PROP_CLASS") or ""), "Building": p.get("BLDG_DESC") or "", "Built": p.get("YR_CONSTR") or "",
               "Acres": round(p["CALC_ACRE"], 2) if p.get("CALC_ACRE") else "", "Building value": p.get("IMPRVT_VAL") or "", "Use": p.get("PROP_USE") or "", "Facility": p.get("FAC_NAME") or ""}
        tax = {k: v for k, v in tax.items() if v not in ("", None)}
    out.append([round(lat, 5), round(lon, 5), r["municipality"], r["county"], r["block"], r["lot"], r["address"] or (p or {}).get("PROP_LOC") or "",
                r["listed_status"], r["list_date"], r["source_file"], how, big, tax])
json.dump({"fields": ["lat", "lon", "municipality", "county", "block", "lot", "address", "listed_status", "list_date", "source", "geocode", "larger_house", "tax"],
           "rows": out, "total_records": len(rows), "note": "Tax fields from the NJGIN statewide parcel composite (MOD-IV). Owner names deliberately omitted."},
          open("site/data/vap.json", "w"), separators=(",", ":"))
print("VAP records", len(rows), "| mapped", len(out), "| newly placed from parcels", newly, "| larger houses", big_n)
