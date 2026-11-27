"""Shared explorer lists. Downloads the shared Google Maps lists (public "anyone with the link" lists) and copies the
Google Earth project export (atlas/inputs/earth_list3.tsv; Earth projects can only be exported from the Earth web app).
Writes raw/gmaps/gmaps_lists.csv for add_lists.py. Only the pin name, address and position are kept."""
import csv, json, os, shutil, urllib.request
LISTS = {"friend": "q9f7ZO3fZotbAMxIU57-mO81XqKjcA", "bandos": "BdDsOlBk37LRHQ_ZNtEt227K7V98aA", "abando": "7_soyiQ-rPmqHsUiMCYkUiPe30vWkQ"}
os.makedirs("raw/gmaps", exist_ok=True); rows = []
for k, lid in LISTS.items():
    u = ("https://www.google.com/maps/preview/entitylist/getlist?authuser=0&hl=en&gl=us&pb=!1m4!1s" + lid +
         "!2e1!3m1!1e1!2e2!3e2!4i2000!6m3!1s!7e81!28e2!16b1")
    try:
        L = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read().decode()[5:])[0]
    except Exception as e:
        print("list", k, "failed:", e); continue
    for it in L[8] or []:
        p = it[1] or []; c = p[5] if len(p) > 5 and p[5] else [None] * 4
        rows.append({"list": k, "name": it[2] or "", "addr": (p[4] if len(p) > 4 and p[4] else (p[2] if len(p) > 2 else "")) or "", "lat": c[2], "lon": c[3]})
if rows:
    w = csv.DictWriter(open("raw/gmaps/gmaps_lists.csv", "w", newline=""), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for src in ("../atlas/inputs/earth_list3.tsv", "atlas/inputs/earth_list3.tsv"):
    if os.path.exists(src): shutil.copy(src, "raw/gmaps/earth_list3.tsv"); break
print("shared list pins", len(rows))
