"""Public property with buildings (NJ MOD-IV class 15C, improvement value above zero; any value, including under $100,000).
Of the ~17,000 such parcels most are town halls, pump stations and parks, so only those whose facility name points to
an empty or idle building are mapped: tax-foreclosed (in rem) houses, urban-renewal holdings, parcels the assessor calls
vacant, publicly owned houses and farmhouses, farm and open-space parcels with buildings, commercial buildings the
public owns, old or historic buildings, and parcels with no facility name. Input raw/c15/c15.json (fetch_15c.py)."""
import json, math, os, pickle, re
from collections import Counter
from shapely.geometry import Point
from shapely.strtree import STRtree
from scipy.spatial import cKDTree

if not os.path.exists("raw/c15/c15.json"): print("15C: no input"); raise SystemExit
REGION = pickle.load(open("raw/region.pkl", "rb")); T = STRtree([c["poly"] for c in REGION])
def county(lat, lon):
    p = Point(lon, lat)
    for i in T.query(p):
        if REGION[i]["poly"].contains(p): return int(i)
    return None
K = math.cos(math.radians(40.3))
def xy(lat, lon): return (lon * 111.32 * K, lat * 110.57)

d = json.load(open("site/data/sites.json")); meta = d["meta"]; S = d["sites"]
CI = {k: i for i, (k, _) in enumerate(meta["cats"])}
if "public" not in CI:
    meta["cats"].append(["public", "Public property with buildings (Class 15C)"]); CI["public"] = len(meta["cats"]) - 1
ST = {s: meta["states"].index(s) for s in ("vacant", "documented")}
CD = {"limbo": meta["cond"].index("Limbo: owned, vacant, awaiting a buyer"), "unv": meta["cond"].index("Condition not verified")}
RULES = [  # key, pattern on the facility name, label, likely empty?
    ("tax", r"TAX (LIEN|SALE|FORECL|TITLE)|FORECLOS|IN REM|TAX DEED", "Taken by the town for unpaid taxes", True),
    ("vacant", r"VACANT|ABANDON|DILAPID|CONDEMN|BOARDED|UNSAFE", "Public parcel the assessor lists as vacant, with a building", True),
    ("renewal", r"URBAN RENEW|REDEVELOP|ACQUISITION|ACQUIRED|BUYOUT|BLUE ACRES|FLOOD", "Bought for renewal, redevelopment or flood buyout", True),
    ("house", r"^(RESIDENCE|RESIDENTIAL|DWELLING|HOUSE|HOME|FARM ?HOUSE|SINGLE FAM|1 FAM|TWO FAM|2 FAM|APARTMENT)S?\b|FARMHOUSE|CARETAKER", "Publicly owned house", False),
    ("farm", r"\bFARM|BARN|PRESERV|GREEN ACRES|OPEN SPACE|CONSERVATION|WILDLIFE|NATURAL AREA|WMA\b|STATE FOREST|STATE PARK|WATERSHED", "Farm or open-space land with buildings", False),
    ("commercial", r"COMMERCIAL|COM/IND|INDUSTRIAL|FACTORY|WAREHOUSE|\bSTORE\b|MOTEL|HOTEL|RESTAURANT|GAS STATION|SERVICE STATION|DINER", "Commercial or industrial building in public hands", False),
    ("historic", r"HISTORIC|\bMILL\b|SCHOOL ?HOUSE|\bOLD |FORMER", "Old or historic building in public hands", False),
    ("blank", r"^$", "Public parcel with a building and no stated use", False)]
tree = cKDTree([xy(x["a"], x["o"]) for x in S])
vap = json.load(open("site/data/vap.json")) if os.path.exists("site/data/vap.json") else {"rows": []}
vtree = cKDTree([xy(r[0], r[1]) for r in vap["rows"]]) if vap["rows"] else None
n = Counter()
for a in json.load(open("raw/c15/c15.json")):
    fac = (a.get("FAC_NAME") or "").strip().upper()
    rule = next((r for r in RULES if re.search(r[1], fac)), None)
    if not rule: continue
    key, _, label, empty = rule
    lat, lon = a["lat"], a["lon"]; k = county(lat, lon)
    if k is None: continue
    q = xy(lat, lon); town = (a.get("MUN_NAME") or "").title().replace(" Twp", " Township").replace(" Boro", " Borough")
    imp = a.get("IMPRVT_VAL") or 0; acres = a.get("CALC_ACRE") or 0
    facts = {"Tax record": f"Class 15C (public property), block {a.get('PCLBLOCK')}, lot {a.get('PCLLOT')}, {town}",
             "Facility name": fac.title() if fac else "None given", "Building value": f"${imp:,.0f}" + (" (low; often an old house, barn or shed)" if imp < 100000 else ""),
             "Land": f"{acres:.2f} acres" if acres else None, "Built": str(a["YR_CONSTR"]) if (a.get("YR_CONSTR") or 0) > 1600 else None,
             "Building": a.get("BLDG_DESC") or None, "Address": a.get("PROP_LOC") or None,
             "VAP": "Also on the town's vacant and abandoned property list" if vtree is not None and vtree.query_ball_point(q, 0.05) else None,
             "Check": "Public ownership is certain; vacancy is not. Caretaker, leased-farm and staff houses are common. Check imagery and the town before treating it as empty."}
    near = tree.query_ball_point(q, 0.04)
    if near:
        j = min(near, key=lambda j: (tree.data[j][0] - q[0]) ** 2 + (tree.data[j][1] - q[1]) ** 2)
        S[j].setdefault("x", {})["Public ownership"] = f"{label}: class 15C, block {a.get('PCLBLOCK')} lot {a.get('PCLLOT')}, building value ${imp:,.0f}"
        n["matched existing"] += 1; continue
    nm = (a.get("PROP_LOC") or "").title() or f"Block {a.get('PCLBLOCK')}, lot {a.get('PCLLOT')}"
    S.append({"i": f"c15{a.get('PAMS_PIN') or round(lat*1e5)}", "a": round(lat, 5), "o": round(lon, 5), "c": CI["public"],
              "s": ST["vacant"] if empty else ST["documented"], "cd": CD["limbo"] if empty else CD["unv"], "lp": 0, "k": k,
              "n": nm, "l": label, **({"A": round(acres, 2)} if acres else {}), "x": {kk: vv for kk, vv in facts.items() if vv},
              "src": "https://njogis-newjersey.opendata.arcgis.com/"})
    n["added " + key] += 1
print("15C:", dict(n))
json.dump(d, open("site/data/sites.json", "w"), separators=(",", ":"), ensure_ascii=False)
