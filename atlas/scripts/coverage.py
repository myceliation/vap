"""Coverage check: how many places of each building class are on the map, by region, from names, labels and details.
Classes with few hits are the gaps to search for next. Writes raw/coverage.md."""
import json, re, os
CLASSES = [
    ("Movie theater", r"\b(cinema|movie theat|theatre|theater|multiplex|cineplex)\b"), ("Drive-in theater", r"drive-?in"),
    ("Shopping mall", r"\bmall\b|shopping (center|centre|plaza)|galleria"), ("Department or big-box store", r"department store|sears|kmart|macy|j\.? ?c\.? penney|toys ?r ?us|bed bath|big lots|walmart|target store"),
    ("Hospital", r"hospital|medical center"), ("Psychiatric hospital or asylum", r"psychiatric|asylum|state hospital|lunatic|insane|developmental center|training school"),
    ("Sanatorium", r"sanatori|sanitari|tuberculosis|preventorium"), ("School", r"\bschool\b|academy|seminary"), ("College or university", r"college|university"),
    ("Church or synagogue", r"church|chapel|synagogue|temple|parish|monastery|convent|abbey"), ("Prison or jail", r"prison|jail|penitentiary|correctional|reformatory"),
    ("Armory", r"armory|armoury"), ("Hotel or motel", r"hotel|motel|motor inn|motor lodge|\binn\b"), ("Resort", r"resort|bungalow colony|borscht"),
    ("Summer camp", r"\bcamp\b"), ("Amusement park", r"amusement|theme park|fun ?land|kiddie"), ("Water park", r"water ?park|waterslide"),
    ("Ski area", r"\bski\b|ski area"), ("Golf course or country club", r"golf|country club"), ("Bowling alley or skating rink", r"bowl(ing)?\b|roller|skating rink|ice rink"),
    ("Racetrack or speedway", r"raceway|racetrack|speedway|race track"), ("Office building or corporate campus", r"office|corporate|headquarters|research center|laborator"),
    ("Factory or plant", r"factory|works\b|manufactur|plant\b"), ("Mill", r"\bmill\b|mills\b"), ("Power plant", r"generating station|power (plant|station)|steam plant"),
    ("Railroad station", r"station\b.*(rail|depot)|railroad station|train station|depot"), ("Airport or airfield", r"airport|airfield|air field|airstrip"),
    ("Bridge", r"\bbridge\b"), ("Tunnel", r"tunnel"), ("Mine or quarry", r"\bmine\b|mines\b|quarry|colliery|shaft"),
    ("Military site", r"military|army|navy|air force|fort\b|nike|missile|radar|bunker|battery\b|arsenal"), ("Farm or barn", r"\bfarm|barn\b|dairy|silo"),
    ("Mansion or estate", r"mansion|estate\b|manor"), ("Gas station", r"gas station|service station|filling station|exxon|mobil|texaco|sunoco|getty"),
    ("Diner or restaurant", r"diner|restaurant|tavern|pizzeria"), ("Bank", r"\bbank\b"), ("Post office", r"post office"), ("Library", r"library"),
    ("Firehouse", r"fire (house|company|station)|firehouse|hose company"), ("Zoo or animal park", r"\bzoo\b|game farm|safari|wild animal"),
    ("Lighthouse", r"lighthouse|light station"), ("Fire lookout tower", r"fire tower|lookout"), ("Water tower or reservoir works", r"water tower|standpipe|pumping station|reservoir"),
    ("Cave or rock shelter", r"\bcaves?\b|cavern|rock shelter"), ("Castle", r"\bcastle"), ("Roller rink", r"roller|skating"),
    ("Indoor play center or trampoline park", r"play cent|playland|trampoline|fun cent|discovery zone|chuck e|laser tag|arcade"),
    ("Indoor water park", r"indoor water ?park|water ?park"), ("Recreation or community center", r"recreation cent|community cent|rec center|\bymca\b|ywca"),
    ("Gym or health club", r"\bgym\b|fitness|health club|athletic club|racquet"), ("Bunker", r"bunker"),
    ("Ship, hulk or boat wreck", r"\bwreck|hulk|shipwreck|ghost ship|boat graveyard|barge"), ("Railcar or locomotive", r"railcar|railway car|locomotive|caboose|trolley|boxcar"),
    ("Junkyard or salvage yard", r"junk ?yard|salvage|scrap"), ("Aircraft wreck", r"aircraft wreck|plane wreck"), ("Abandoned airfield", r"airfield|aerodrome"),
    ("Pier", r"\bpier"), ("Canal", r"\bcanal"), ("Silo or water tower", r"\bsilo|water tower|water tank"), ("Ski lift", r"ski lift|chairlift|t-bar"),
    ("Cemetery", r"cemetery|burial|graveyard"), ("Ghost town or village", r"ghost town|village site|abandoned village|lost town"),
]
regions = [("NJ core", "site/data/sites.json")] + [(r.upper(), f"ne/{r}/site/data/sites.json") for r in ("ny", "pa", "md", "ne", "ca")]
counts = {}
for reg, p in regions:
    if not os.path.exists(p): continue
    S = json.load(open(p))["sites"]
    txt = [" ".join([s.get("n", ""), s.get("l", ""), " ".join(str(v) for v in (s.get("x") or {}).values())[:300]]).lower() for s in S]
    for name, rx in CLASSES:
        r = re.compile(rx, re.I); counts.setdefault(name, {})[reg] = sum(1 for t in txt if r.search(t))
regs = [r for r, p in regions if os.path.exists(p)]
lines = ["| Class | " + " | ".join(regs) + " |", "|---|" + "---|" * len(regs)]
for name, _ in CLASSES:
    lines.append(f"| {name} | " + " | ".join(str(counts[name].get(r, 0)) for r in regs) + " |")
open("raw/coverage.md", "w").write("\n".join(lines) + "\n"); print("\n".join(lines))
