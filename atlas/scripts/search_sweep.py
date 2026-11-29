"""Search sweep for the Decay Atlas: run clustered boolean searches for every building class in every county of the
map, then read the result pages for street addresses that sit in the same sentence as a status word.

Runs on your own computer, started by you (the Urbex Harvest app's "Search sweep" step, or the command line).

Search backends (both free):
  ddgs     - the open-source ddgs library (pip install ddgs). It queries DuckDuckGo, Bing, Brave, Google, Mojeek,
             Yahoo and others itself. Pick engines with --engines (default "auto").
  searxng  - your own SearXNG metasearch server (https://docs.searxng.org; run it with Docker). Give its address,
             for example --searxng http://localhost:8888. Enable "json" under search: formats: in its settings.yml.
Pace: one search every --delay seconds (default 6, with jitter). When an engine refuses or rate-limits, the sweep
waits 10 minutes and tries once more, and stops after three refusals in a row so you can resume later. It does not
solve CAPTCHAs or rotate proxies. Progress is saved after every search, so a stopped sweep resumes where it left off.

Searches (about 22,000 for the whole map; shuffled so each run covers the whole region a little more):
  - every building class in every county:
    ("abandoned" OR "permanently closed" OR "shuttered" OR "vacant" OR "demolished") "<class>" "<county>" <state>
  - per county: sheriff and tax sales, condemned buildings, seized or forfeited property, buildings slated for
    demolition, stalled construction, buildings vacant for years, ghost and dying towns, Reddit, Patch, urbex sites
    (Urbexology, UER, Opacity, Abandoned America, Atlas Obscura, Weird NJ and others), NJ redevelopment areas
  - every news outlet in news_outlets.json (site: search with status words)
Search results from social sites are kept in the results file (title, link, snippet) but their pages are not read.
Outputs (in --out):
  search_results.csv  every result: query, class, county, state, title, link, snippet
  sweep_hits.json     addresses read from the result pages, geocoded with the Census geocoder and kept only when
                      they fall in the county that was searched (same format as news_hits.json)
Usage: python search_sweep.py --out search [--backend ddgs|searxng] [--states NJ,PA] [--classes "roller rink,castle"]
                              [--limit 500] [--pages-only]"""
import argparse, csv, json, os, random, re, sys, time, urllib.parse, urllib.request, urllib.robotparser
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import news_scan as ns

CLASSES = ns.CLASSES  # (tier, label, words) from search_classes.txt
STATUS = '("abandoned" OR "permanently closed" OR "shuttered" OR "vacant" OR "demolished")'
SKIP_HOSTS = re.compile(r"facebook\.|instagram\.|tiktok\.|twitter\.|x\.com|pinterest\.|youtube\.|linkedin\.|reddit\.|discord\.|yelp\.|tripadvisor\.|zillow\.|realtor\.com|redfin\.")
STATE_NAMES = {"NJ": "New Jersey", "NY": "New York", "PA": "Pennsylvania", "DE": "Delaware", "MD": "Maryland", "DC": "District of Columbia", "CT": "Connecticut",
               "RI": "Rhode Island", "MA": "Massachusetts", "VT": "Vermont", "NH": "New Hampshire", "ME": "Maine", "QC": "Quebec", "NB": "New Brunswick",
               "NS": "Nova Scotia", "PE": "Prince Edward Island"}


URBEX_SITES = [["urbexology.com", "uer.ca", "opacity.us", "abandonedamerica.us"], ["atlasobscura.com", "weirdnj.com", "sometimes-interesting.com", "abandonedonline.net"]]
COUNTY_FAMILIES = [  # (label, query with {place}); run once per county
    ("old forums", '(forum OR "message board" OR viewtopic OR showthread OR phpBB OR vBulletin OR XenForo) (abandoned OR ruins OR "ghost town" OR "lost town" OR "old foundation") {place}'),
    ("sheriff or tax sale", '("sheriff sale" OR "tax sale" OR "tax foreclosure") (property OR house OR building) {place}'),
    ("condemned", '("condemned" OR "unsafe structure" OR "unfit for occupancy") building {place}'),
    ("seized or forfeited", '("forfeited" OR "seized" OR "forfeiture") ("real property" OR mansion OR estate OR house) {place}'),
    ("slated for demolition", '("slated for demolition" OR "set to be demolished" OR "will be demolished" OR "demolition permit") {place}'),
    ("stalled construction", '("stalled" OR "unfinished" OR "construction halted" OR "never completed") (building OR tower OR development) {place}'),
    ("vacant for years", '("vacant since" OR "sat vacant" OR "empty for years" OR "abandoned for decades") {place}'),
    ("ghost or dying town", '("ghost town" OR "abandoned village" OR "dying town" OR "lost town") {place}'),
    ("reddit", 'site:reddit.com ("abandoned" OR "urbex" OR "derelict" OR "urban exploration") {place}'),
    ("patch", 'site:patch.com ("abandoned" OR "demolished" OR "vacant" OR "permanently closed" OR "condemned") {place}'),
] + [(f"urbex sites {i + 1}", "(" + " OR ".join(f"site:{x}" for x in g) + ") {place}") for i, g in enumerate(URBEX_SITES)]
NJ_ONLY = [("redevelopment area", '"area in need of redevelopment" {place}')]
FRENCH = [("abandonné (fr)", '("bâtiment abandonné" OR "à l\'abandon" OR "fermé définitivement" OR "sera démoli" OR "démolition" OR "vacant depuis") {place}'),
          ("village fantôme (fr)", '("village fantôme" OR "ville fantôme" OR "usine abandonnée" OR "église fermée" OR "école fermée") {place}')]
OUTLET_Q = 'site:{site} ("demolished" OR "abandoned building" OR "permanently closed" OR "vacant building" OR "condemned" OR "slated for demolition")'


class Blocked(Exception): pass


def search_ddgs(q, engines, n=20):
    try:
        from ddgs import DDGS
    except ImportError:
        import subprocess; subprocess.run([sys.executable, "-m", "pip", "install", "--user", "ddgs"], check=True)
        import site, importlib; importlib.reload(site); sys.path.append(site.getusersitepackages()); from ddgs import DDGS
    try:
        return [{"title": r.get("title", ""), "link": r.get("href", ""), "snippet": r.get("body", "")} for r in DDGS().text(q, max_results=n, backend=engines, region="us-en")]
    except Exception as e:
        if re.search(r"ratelimit|202|403|429|captcha|blocked", str(e), re.I): raise Blocked(str(e))
        if "No results" in str(e): return []
        raise


def search_searxng(q, base, n=20):
    u = base.rstrip("/") + "/search?" + urllib.parse.urlencode({"q": q, "format": "json", "language": "en-US"})
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": ns.UA}), timeout=60))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429): raise Blocked(f"HTTP {e.code}")
        raise
    if d.get("unresponsive_engines") and not d.get("results"): raise Blocked(str(d["unresponsive_engines"])[:200])
    return [{"title": r.get("title", ""), "link": r.get("url", ""), "snippet": r.get("content", "")} for r in d.get("results", [])[:n]]


def geocode_county(addr, town, st, cache):
    """Census geocoder with geographies, so a hit can be checked against the county that was searched."""
    key = f"g|{addr}|{town}|{st}"
    if key in cache: return cache[key]
    q = f"{addr}, {town}, {st}" if town else f"{addr}, {st}"
    u = "https://geocoding.geo.census.gov/geocoder/geographies/onelineaddress?" + urllib.parse.urlencode(
        {"address": q, "benchmark": "Public_AR_Current", "vintage": "Current_Current", "layers": "Counties", "format": "json"})
    res = None
    try:
        m = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": ns.UA}), timeout=40))["result"]["addressMatches"]
        if m:
            c = (m[0].get("geographies", {}).get("Counties") or [{}])[0].get("NAME", "")
            res = [m[0]["coordinates"]["y"], m[0]["coordinates"]["x"], m[0]["matchedAddress"], c]
    except Exception:
        res = "error"
    cache[key] = res; time.sleep(0.3)
    return res


def run(out, backend="ddgs", engines="auto", searxng="http://localhost:8888", states=None, classes=None, limit=500, delay=6.0,
        pages_only=False, log=print, stop=lambda: False):
    os.makedirs(out, exist_ok=True)
    counties = json.load(open(os.path.join(HERE, "counties.json")))
    if states: counties = [c for c in counties if c[1] in states]
    cls = [c for c in CLASSES if not classes or c[1] in classes]
    prog_p, res_p = os.path.join(out, "search_progress.json"), os.path.join(out, "search_results.csv")
    done = set(json.load(open(prog_p))) if os.path.exists(prog_p) else set()
    new_file = not os.path.exists(res_p)
    if not pages_only:
        todo = []
        for cn, st in counties:
            place = f'"{cn}"' if st in ("QC", "NB", "NS", "PE") else f'"{cn}" {STATE_NAMES.get(st, st)}'
            for tier, lab, words in cls:
                q = f'{STATUS} (' + " OR ".join(f'"{w}"' for w in words[:8]) + f') {place}'  # engines cut very long queries; 8 words is safe
                todo.append((f"{lab}|{cn}|{st}", q, lab, cn, st, tier))
            for lab, q in COUNTY_FAMILIES + (NJ_ONLY if st == "NJ" else []) + (FRENCH if st in ("QC", "NB") else []):
                todo.append((f"{lab}|{cn}|{st}", q.format(place=place), lab, cn, st, 1))
        op = os.path.join(HERE, "news_outlets.json")
        for o in (json.load(open(op)) if os.path.exists(op) else []):
            if not states or o["state"] in states: todo.append((f"outlet|{o['site']}", OUTLET_Q.format(site=o["site"]), "news outlet", "", o["state"], 1))
        # leads: museums, historical societies, libraries and other collections whose organisation has ended
        # (scripts/fetch_lost_collections.py). Each name is searched once for news of a closing, sale or demolition.
        for lp in (os.path.join(HERE, "collection_leads.txt"), os.path.join(HERE, "backtest_leads.txt")):
            if not os.path.exists(lp): continue
            for line in open(lp, encoding="utf-8"):
                    if line.startswith("#") or line.count("|") < 2: continue
                    nm, town, st = [x.strip() for x in line.rstrip("\n").split("|")[:3]]
                    if states and st not in states: continue
                    q = f'"{nm}" (closed OR closing OR abandoned OR vacant OR demolished OR sold OR dissolved OR "for sale") {town} {STATE_NAMES.get(st, st)}'
                    todo.append((f"lead|{nm}|{st}", q, "collection lead" if "collection" in lp else "missed explorer-list place", "", st, 2))
        todo = [t for t in todo if t[0] not in done]
        bp = os.path.join(HERE, "backtest_boost.txt")  # kinds and counties the backtest says are missed most
        boost = {l.strip() for l in open(bp, encoding="utf-8") if l.strip() and not l.startswith("#")} if os.path.exists(bp) else set()
        if boost:
            todo = [(k, q, c, cn, st, 0 if (c in boost or f"county:{cn}, {st}" in boost) else tier) for k, q, c, cn, st, tier in todo]
        random.Random(7).shuffle(todo)  # spread the load over engines and places; the order stays the same between runs
        todo.sort(key=lambda t: t[5])   # tier 1 everywhere first, then tier 2, then tier 3
        log(f"{len(todo)} searches left in this sweep ({len(done)} done before); running up to {limit} now")
        blocks = 0; ran = 0
        with open(res_p, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new_file: w.writerow(["query", "class", "county", "state", "title", "link", "snippet"])
            for key, q, c, cn, st, tier in todo:
                if stop() or ran >= limit: break
                try:
                    rows = search_searxng(q, searxng) if backend == "searxng" else search_ddgs(q, engines)
                    blocks = 0
                except Blocked as e:
                    blocks += 1; log(f"search engine refused ({e}); waiting 10 minutes ({blocks} of 3)")
                    if blocks >= 3: log("Stopped after three refusals in a row. Run again later to resume."); break
                    for _ in range(600):
                        if stop(): break
                        time.sleep(1)
                    continue
                except Exception as e:
                    log(f"search error: {e}"); time.sleep(delay); continue
                for r in rows: w.writerow([q, c, cn, st, r["title"], r["link"], r["snippet"][:400]])
                f.flush(); done.add(key); ran += 1
                json.dump(sorted(done), open(prog_p, "w"))
                if ran % 25 == 0: log(f"{ran} searches this run, {len(done)} in all")
                time.sleep(delay + random.uniform(0, delay / 2))
    # read the result pages
    hits_p, cache_p, seen_p = os.path.join(out, "sweep_hits.json"), os.path.join(out, "sweep_geocache.json"), os.path.join(out, "pages_read.json")
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    seen = set(json.load(open(seen_p))) if os.path.exists(seen_p) else set()
    old = json.load(open(hits_p))["hits"] if os.path.exists(hits_p) else []
    hits = {(h["addr"], h["kind"]): h for h in old}
    robots = {}
    rows = list(csv.DictReader(open(res_p, encoding="utf-8"))) if os.path.exists(res_p) else []
    log(f"reading result pages ({len(rows)} results, {len(seen)} pages read before)")
    for i, r in enumerate(rows):
        if stop(): break
        link = r["link"]
        if not link.startswith("http") or link in seen or SKIP_HOSTS.search(link) or link.lower().endswith(".pdf"): continue
        seen.add(link); host = urllib.parse.urlparse(link).netloc
        if host not in robots:
            rp = urllib.robotparser.RobotFileParser(); rp.set_url(f"https://{host}/robots.txt")
            try: rp.read()
            except Exception: rp = None
            robots[host] = rp
        if robots[host] is not None and not robots[host].can_fetch(ns.UA, link): continue
        try:
            req = urllib.request.Request(link, headers={"User-Agent": ns.UA, "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                if "html" not in (resp.headers.get("Content-Type") or ""): continue
                page = resp.read(2_000_000).decode("utf-8", "replace")
        except Exception:
            continue
        title = re.search(r"(?is)<title[^>]*>(.*?)</title>", page); title = ns.text_of(title.group(1))[:160] if title else r["title"][:160]
        body = ns.text_of(page)
        for s in ns.sentences(body):
            if len(s) > 600: continue
            kind = next((k for k, rx in ns.KINDS if rx.search(s)), None)
            if not kind: continue
            for m in ns.ADDR.finditer(s):
                addr = re.sub(r"\s+", " ", m.group(1)).rstrip(".")
                town = ns.town_from(title) or ns.town_from(s)
                g = geocode_county(addr, town, r["state"], cache)
                if not g or g == "error": continue
                if r["county"] and r["county"].split()[0].lower() not in (g[3] or "").lower(): continue  # outside the county that was searched
                if f", {r['state']}," not in g[2]: continue
                h = hits.setdefault((g[2], kind), {"lat": round(g[0], 6), "lon": round(g[1], 6), "addr": g[2], "town": town, "state": r["state"], "kind": kind,
                                                    "kinds": [kind], "date": "", "reports": [], "class": r["class"]})
                if len(h["reports"]) < 5 and link not in [x["link"] for x in h["reports"]]:
                    h["reports"].append({"date": "", "title": title, "link": link, "site": host, "kind": kind})
        if i % 50 == 0:
            json.dump(sorted(seen), open(seen_p, "w")); json.dump(cache, open(cache_p, "w"))
            json.dump({"made": time.strftime("%Y-%m-%d"), "hits": list(hits.values())}, open(hits_p, "w"))
            log(f"pages: {len(seen)} read, {len(hits)} addresses found")
        time.sleep(1.5)
    json.dump(sorted(seen), open(seen_p, "w")); json.dump(cache, open(cache_p, "w"))
    json.dump({"made": time.strftime("%Y-%m-%d"), "hits": list(hits.values())}, open(hits_p, "w"))
    log(f"done: {len(hits)} addresses in {hits_p}")
    return list(hits.values())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="search"); ap.add_argument("--backend", default="ddgs", choices=["ddgs", "searxng"])
    ap.add_argument("--engines", default="auto", help='ddgs engines, for example "duckduckgo,bing,mojeek" or "auto"')
    ap.add_argument("--searxng", default="http://localhost:8888"); ap.add_argument("--states", help="comma list, for example NJ,PA")
    ap.add_argument("--classes", help="comma list of classes; default all"); ap.add_argument("--limit", type=int, default=500, help="most searches this run")
    ap.add_argument("--delay", type=float, default=6.0); ap.add_argument("--pages-only", action="store_true", help="skip searching; only read result pages")
    a = ap.parse_args()
    run(a.out, a.backend, a.engines, a.searxng, a.states.split(",") if a.states else None, [c.strip() for c in a.classes.split(",")] if a.classes else None,
        a.limit, a.delay, a.pages_only, log=lambda m: print(m, flush=True))
