"""Shared rules turning raw/wrecks.json records (fetch_wrecks.py) into map places. Used by add_status.py and ne_regions.py."""
KINDS = {"ship": ("wreck", "Ship or boat wreck"), "aircraft": ("wreck", "Aircraft wreck"), "railcar": ("wreck", "Railcar or locomotive (static, stored or derelict)"),
         "junkyard": ("wreck", "Scrap or salvage yard"), "drivein": ("amuse", "Former drive-in theater"), "airfield": ("transport", "Abandoned airfield"),
         "pier": ("transport", "Abandoned pier"), "lighthouse": ("transport", "Lighthouse no longer in service"), "canal": ("transport", "Abandoned canal"),
         "dam": ("water", "Breached or removed dam"), "skilift": ("ski", "Abandoned ski lift"), "tower": ("industry", "Disused tower, silo or water tank")}
OSM = {"n": "node", "w": "way", "r": "relation"}


def record(r, CI, SI, CD):
    cat, lab = KINDS[r["kind"]]; t = r.get("tags") or {}; life = r.get("life")
    if r["kind"] == "ship" and r.get("underwater"): lab = "Shipwreck (underwater)"
    if r["kind"] == "ship" and t.get("seamark:wreck:category") in ("hulk", "showing_portion_of_hull"): lab = "Ship hulk (visible)"
    if life in ("demolished", "removed"): st, cd = "documented", "Demolished"
    elif life == "ruins": st, cd = "ruins", "Partly demolished or burned"
    elif life == "abandoned": st, cd = "abandoned", "Standing, abandoned"
    elif life in ("disused", "breached"): st, cd = "disused", "Condition not verified"
    elif r["src"] == "overture": st, cd = "documented", "Active: operating, reopened or reused"
    else: st, cd = "documented", "Condition not verified"
    x = {k: v for k, v in {"Sunk": t.get("wreck:date_sunk"), "Type": t.get("wreck:type"), "Visible at low tide": t.get("wreck:visible_at_low_tide"),
                           "Built": t.get("start_date"), "Ended": t.get("end_date"), "Operator": t.get("operator"), "Access": t.get("access"),
                           "Description": t.get("description"), "Listing": t.get("Listing")}.items() if v}
    if r["kind"] == "junkyard": x["Note"] = "Most salvage yards are working businesses on private land; ask at the office."
    if r["kind"] == "railcar": x["Note"] = "Includes cars on static display in parks and museums as well as stored and derelict ones."
    src = f"https://www.openstreetmap.org/{OSM[r['id'][0]]}/{r['id'][1:]}" if r["src"] == "osm" else "https://overturemaps.org/"
    return {"i": "wk" + r["id"], "a": round(r["lat"], 5), "o": round(r["lon"], 5), "c": CI[cat], "s": SI[st], "cd": CD[cd], "lp": 0, "l": lab,
            "n": r.get("name") or "", "x": x, "src": src}
