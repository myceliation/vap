"""News scan for the Decay Atlas: find street addresses that local news reports describe as demolished, set for
demolition, vacant, closing, condemned, in a redevelopment area, at sheriff sale or seized.

How it works
  1. Many local and real-estate news sites run on WordPress, which offers a public search API
     (https://<site>/wp-json/wp/v2/posts?search=...). The scan asks each site in SITES for posts from the last
     few years that use the search terms, a page of 100 posts at a time.
  2. In each post it keeps only sentences that contain both a street address and a status word, so a passing
     mention of an address does not count.
  3. Addresses are geocoded with the free US Census geocoder (no key). Results are cached in news_geocache.json.
  4. Output: news_hits.json and news_hits.csv, one row per address, with the headline, date and link.
     No article text is stored.

Run it on any computer with Python 3.9+ (no extra packages):
    python news_scan.py --out <folder> [--years 5] [--pages 10] [--sites my_sites.txt]
The urbex_harvest app runs it as its "News sites" step, and the monthly GitHub Actions build runs it too.
Sites that refuse the API (for example by returning 403) are skipped and listed in the log; nothing tries to get around them.
"""
import argparse, csv, html, json, os, re, sys, time, urllib.parse, urllib.request, datetime as dt

# (base URL, default town or "", state). Add more WordPress news sites here or in a --sites file ("url,town,state" per line).
SITES = [
    ("https://re-nj.com", "", "NJ"), ("https://parsippanyfocus.com", "Parsippany", "NJ"), ("https://www.roi-nj.com", "", "NJ"),
    ("https://jerseydigs.com", "", "NJ"), ("https://morristowngreen.com", "Morristown", "NJ"), ("https://newjerseyglobe.com", "", "NJ"),
    ("https://www.njspotlightnews.org", "", "NJ"), ("https://hudsonreporter.com", "", "NJ"), ("https://baristanet.com", "Montclair", "NJ"),
    ("https://www.insidernj.com", "", "NJ"), ("https://www.centraljersey.com", "", "NJ"), ("https://www.communitynews.org", "", "NJ"),
    ("https://www.thesandpaper.net", "", "NJ"), ("https://www.pinebarrenstribune.com", "", "NJ"), ("https://www.nj1015.com", "", "NJ"),
    ("https://www.70and73.com", "", "NJ"), ("https://www.njbiz.com", "", "NJ"), ("https://www.tapinto.net", "", "NJ"),
    ("https://www.brownstoner.com", "Brooklyn", "NY"), ("https://www.6sqft.com", "", "NY"), ("https://hudsonvalleyone.com", "", "NY"),
    ("https://billypenn.com", "Philadelphia", "PA"), ("https://whyy.org", "", "PA"), ("https://www.nextpittsburgh.com", "Pittsburgh", "PA"),
    ("https://www.publicsource.org", "Pittsburgh", "PA"), ("https://www.baltimorebrew.com", "Baltimore", "MD"),
    ("https://www.baltimorefishbowl.com", "Baltimore", "MD"), ("https://ctmirror.org", "", "CT"), ("https://www.universalhub.com", "Boston", "MA"),
]
TERMS = ["demolished", "demolition", "to be demolished", "torn down", "razed", "vacant building", "vacant office", "abandoned building",
         "area in need of redevelopment", "closing permanently", "permanently closed", "shuttered", "condemned", "sheriff sale",
         "tax foreclosure", "forfeiture", "seized property", "blighted", "roller rink", "skating rink", "water park",
         "trampoline park", "bowling alley closing", "gym closing", "recreation center closed", "castle", "cave", "drive-in", "movie theater closing", "mall closing"]
SUFFIX = (r"Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Boulevard|Blvd|Way|Lane|Ln|Court|Ct|Place|Pl|Parkway|Pkwy|Highway|Hwy|"
          r"Plaza|Plz|Terrace|Ter|Turnpike|Tpke|Pike|Circle|Square|Row")
ADDR = re.compile(r"\b(\d{1,5}(?:-\d{1,5})?(?:\s+(?:N|S|E|W|North|South|East|West)\.?)?(?:\s+(?:[A-Z][a-zA-Z'\.]+|\d{1,3}(?:st|nd|rd|th))){1,4}\s+(?:" + SUFFIX + r")\b\.?"
                  r"|\d{1,5}\s+(?:U\.?S\.?\s+|State\s+)?Route\s+\d{1,3}[A-Z]?)")
TOWN = re.compile(r"\b(?:in|of)\s+((?:[A-Z][a-z]+(?:-[A-Z][a-z]+)?)(?:\s+(?:[A-Z][a-z]+|Twp\.?|Township|Borough|City)){0,2})")
NOT_TOWN = {"New Jersey", "New York", "Pennsylvania", "Maryland", "Connecticut", "The", "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December", "Real Estate", "America", "North Jersey", "South Jersey", "Central Jersey"}
KINDS = [  # (kind, pattern) — first match in the sentence wins
    ("demolished", re.compile(r"\b(was|were|has been|have been|had been|being)\s+(demolished|razed|torn down|knocked down|leveled)|\bdemolition (was|is) (complete|finished|under way|underway)|\bdemolished (in|last)\b", re.I)),
    ("slated", re.compile(r"\b(will be|to be|set to be|slated to be|plans? to|would be|is set to|are set to)\s+(demolish|raze|razed|demolished|torn down|knock(ed)? down|come down)|\bslated for demolition|\bdemolition (permit|plan|is (expected|scheduled|planned|slated))|\bset for demolition", re.I)),
    ("seized", re.compile(r"\b(forfeit(ed|ure)|seized)\b", re.I)),
    ("sheriff", re.compile(r"\bsheriff'?s? sale|\btax (sale|lien foreclosure)|\bforeclos(ed|ure)\b", re.I)),
    ("condemned", re.compile(r"\bcondemned\b|\bunsafe structure|\bimminent(ly)? dangerous", re.I)),
    ("closing", re.compile(r"\b(will|to|would) (close|shut) (its|their) doors|\b(will|to) close permanently|\bclosed (its|their) doors|\bclosed permanently|\bpermanently closed|\bclosing (its|their) doors|\bclosing permanently|\bshuttered|\bshut down (in|last|after)|\bcease(d)? operations", re.I)),
    ("vacant", re.compile(r"\b(vacant|abandoned|empty|boarded[- ]up|derelict|dilapidated|long-shuttered|blighted) (building|office|offices|store|storefront|house|home|rowhouse|property|factory|mill|hotel|motel|school|church|warehouse|structure|theater|theatre|mansion|hospital|plant|site of a)|\b(has|have|had) (been|sat|stood|remained) (vacant|empty|abandoned)|\bsat (empty|vacant|idle)|\bvacant (since|for (years|decades|more than))", re.I)),
    ("redevelopment", re.compile(r"\barea in need of (re)?development|\bin need of rehabilitation|\bredevelopment area", re.I)),
]
# every class of building in the atlas, searched with a status word so local sites return their own reports
CLASS_WORDS = ["office building", "corporate campus", "hotel", "motel", "mall", "shopping center", "department store", "movie theater", "drive-in",
               "hospital", "nursing home", "psychiatric hospital", "school", "college", "church", "synagogue", "factory", "mill", "warehouse",
               "power plant", "rail station", "golf course", "country club", "roller rink", "skating rink", "bowling alley", "water park",
               "trampoline park", "arcade", "gym", "YMCA", "recreation center", "amusement park", "ski area", "summer camp", "resort",
               "mansion", "castle", "farm", "diner", "restaurant", "bank branch", "post office", "police station", "firehouse", "town hall",
               "courthouse", "armory", "prison", "library", "lodge", "Elks lodge", "VFW post", "Masonic temple", "club", "tunnel", "bunker", "cave",
               "nike missile site", "landfill", "quarry", "mine", "bridge", "marina", "airport", "racetrack", "ship", "shipwreck", "barge",
               "ferry", "tugboat", "railcar", "caboose", "locomotive", "trolley", "junkyard", "salvage yard", "plane wreck", "airfield", "pier",
               "lighthouse", "canal", "dam", "water tower", "silo", "grain elevator", "ski lift", "boat graveyard"]
CLASS_TERMS = [f"{w} {c}" for c in CLASS_WORDS for w in ("abandoned", "closed")]
_here = os.path.dirname(os.path.abspath(__file__))
for _f in (os.path.join(_here, "news_sites.txt"),):
    if os.path.exists(_f):
        SITES = SITES + [tuple((l.strip().split(",") + ["", ""])[:3]) for l in open(_f) if l.strip() and not l.startswith("#")]
_o = os.path.join(_here, "news_outlets.json")  # every outlet in the outlet list is tried; ones without the WordPress API are skipped quickly
if os.path.exists(_o):
    SITES = SITES + [("https://" + o["site"], "", o["state"]) for o in json.load(open(_o)) if o["state"] not in ("QC", "NB", "NS", "PE")]
SITES = list({s[0].rstrip("/").replace("://www.", "://"): s for s in SITES}.values())
UA = "decay-atlas-news-scan/1.0 (+https://myceliation.github.io/vap/)"


def get(url, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def text_of(h):
    h = re.sub(r"(?is)<(script|style|figure|figcaption).*?</\1>", " ", h)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))).strip()


def sentences(t):
    return re.split(r"(?<=[\.\!\?])\s+(?=[A-Z\"“])", t)


def town_from(*texts, default=""):
    for t in texts:
        for m in TOWN.finditer(t or ""):
            v = m.group(1).strip()
            if v not in NOT_TOWN and not re.match(r"^(The|A|An)\b", v): return v
    return default


def geocode(addr, town, st, cache):
    key = f"{addr}|{town}|{st}"
    if key in cache: return cache[key]
    q = f"{addr}, {town}, {st}" if town else f"{addr}, {st}"
    u = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?" + urllib.parse.urlencode({"address": q, "benchmark": "Public_AR_Current", "format": "json"})
    res = None
    try:
        _, b = get(u, 30); m = json.loads(b)["result"]["addressMatches"]
        if m: res = [m[0]["coordinates"]["y"], m[0]["coordinates"]["x"], m[0]["matchedAddress"]]
    except Exception:
        res = "error"
    cache[key] = res; time.sleep(0.3)
    return res


def scan(out, years=5, pages=10, sites=None, log=print, stop=None, reparse=False, quick=False, workers=8):
    os.makedirs(out, exist_ok=True)
    after = (dt.date.today() - dt.timedelta(days=365 * years)).isoformat() + "T00:00:00"
    gpath = os.path.join(out, "news_geocache.json")
    cache = json.load(open(gpath)) if os.path.exists(gpath) else {}
    posts, hits, refused = {}, {}, []
    ppath = os.path.join(out, "news_posts.json")  # fetched posts, kept so the parsing can be rerun without fetching again
    if reparse and os.path.exists(ppath):
        posts = {k: tuple(v) for k, v in json.load(open(ppath)).items()}; sites = []
    import threading
    from concurrent.futures import ThreadPoolExecutor
    lock = threading.Lock()

    def one(site):  # sites run side by side; requests to any one site stay one at a time with pauses
        base, dtown, st = site
        if stop and stop(): return
        api = base.rstrip("/") + "/wp-json/wp/v2/posts"
        try:
            get(api + "?per_page=1&_fields=id")
        except Exception as e:
            with lock: refused.append(f"{base} ({getattr(e, 'code', '') or type(e).__name__})")
            log(f"skip {base}: {e}"); return
        mine = {}
        for term in TERMS + ([] if quick else CLASS_TERMS):
            for page in range(1, (pages if term in TERMS else 2) + 1):
                if stop and stop(): break
                q = urllib.parse.urlencode({"search": term, "after": after, "per_page": 100, "page": page, "_fields": "id,date,link,title,content"})
                try:
                    _, b = get(f"{api}?{q}", 60); batch = json.loads(b)
                except Exception:
                    break  # past the last page, or the site stopped answering
                if not isinstance(batch, list) or not batch: break
                for p in batch: mine.setdefault(p["link"], (p, dtown, st, base))
                if len(batch) < 100: break
                time.sleep(1)
            time.sleep(0.5)
        with lock:
            for k, v in mine.items(): posts.setdefault(k, v)
        log(f"{base}: {len(mine)} posts")
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, SITES if sites is None else sites))
    if not reparse:
        json.dump({k: [{"date": v[0].get("date"), "link": v[0].get("link"), "title": v[0].get("title"), "content": v[0].get("content")}, v[1], v[2], v[3]] for k, v in posts.items()}, open(ppath, "w"))
    log(f"{len(posts)} posts in all; reading them for addresses")
    for link, (p, dtown, st, base) in posts.items():
        title = text_of(p.get("title", {}).get("rendered", "")); body = text_of(p.get("content", {}).get("rendered", ""))
        for s in sentences(body):
            if len(s) > 600: continue
            kind = next((k for k, rx in KINDS if rx.search(s)), None)
            if not kind: continue
            for m in ADDR.finditer(s):
                addr = re.sub(r"\s+", " ", m.group(1)).rstrip(".")
                if re.match(r"^\d{4}\s", addr) and int(addr[:4]) in range(1800, 2100) and not re.search(SUFFIX, addr.split(" ", 1)[1][:20]): continue
                town = town_from(title) or dtown or town_from(s)
                k = (addr.lower(), town.lower())
                h = hits.setdefault(k, {"addr": addr, "town": town, "state": st, "kinds": set(), "reports": []})
                h["kinds"].add(kind)
                if len(h["reports"]) < 5 and link not in [r["link"] for r in h["reports"]]:
                    h["reports"].append({"date": p.get("date", "")[:10], "title": title[:160], "link": link, "site": urllib.parse.urlparse(base).netloc, "kind": kind})
    log(f"{len(hits)} addresses; geocoding with the Census geocoder")
    rows = []
    for i, h in enumerate(hits.values()):
        if stop and stop(): break
        g = geocode(h["addr"], h["town"], h["state"], cache)
        if i % 50 == 0:
            json.dump(cache, open(gpath, "w")); log(f"geocoded {i}/{len(hits)}")
        if not g or g == "error": continue
        if h["state"] and f", {h['state']}," not in g[2]: continue  # matched a street of the same name in another state
        order = [k for k, _ in KINDS]
        kind = min(h["kinds"], key=order.index)
        rows.append({"lat": round(g[0], 6), "lon": round(g[1], 6), "addr": g[2], "town": h["town"], "state": h["state"], "kind": kind,
                     "kinds": sorted(h["kinds"], key=order.index), "date": max(r["date"] for r in h["reports"]), "reports": sorted(h["reports"], key=lambda r: r["date"], reverse=True)})
    json.dump(cache, open(gpath, "w"))
    json.dump({"made": dt.date.today().isoformat(), "refused": refused, "hits": rows}, open(os.path.join(out, "news_hits.json"), "w"), indent=0)
    with open(os.path.join(out, "news_hits.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["lat", "lon", "address", "town", "state", "status", "latest report", "headline", "link"])
        for r in rows: w.writerow([r["lat"], r["lon"], r["addr"], r["town"], r["state"], r["kind"], r["date"], r["reports"][0]["title"], r["reports"][0]["link"]])
    log(f"wrote {len(rows)} geocoded addresses to {out}; sites that refused: {', '.join(refused) or 'none'}")
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="raw/news"); ap.add_argument("--years", type=int, default=5); ap.add_argument("--pages", type=int, default=10)
    ap.add_argument("--sites", help="text file, one 'url,town,state' per line")
    ap.add_argument("--quick", action="store_true", help="status words only, without the class-by-class searches (about a tenth of the requests)")
    ap.add_argument("--workers", type=int, default=8, help="sites searched at the same time (each site still gets one request at a time)")
    ap.add_argument("--reparse", action="store_true", help="reuse the posts saved by the last run (news_posts.json) instead of fetching")
    a = ap.parse_args()
    S = None
    if a.sites:
        S = [tuple((l.strip().split(",") + ["", ""])[:3]) for l in open(a.sites) if l.strip() and not l.startswith("#")]
    scan(a.out, a.years, a.pages, S, log=lambda m: print(m, flush=True), reparse=a.reparse, quick=a.quick, workers=a.workers)
