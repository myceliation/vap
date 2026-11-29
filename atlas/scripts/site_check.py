#!/usr/bin/env python3
"""Website checks for every mapped place that has a website on record, in all categories and all regions.

  python tools/site_check.py targets SITES.json ... --overture raw/overture/all.parquet   (build machine)
  python tools/site_check.py check                                                         (harvest app step)
  python tools/site_check.py apply SITES.json ...                                          (build, before rate.py)

targets  Finds a website for each place: Overture Maps listings of the same name within 80 m (open or closed),
         and any "Website" detail already on the place. Writes raw/sitecheck/targets.json.
check    Opens each website's home page once (one request per site, at most one request a second to any one
         host, robots.txt obeyed) and asks the Internet Archive Wayback Machine for the newest capture.
         Results are cached in raw/sitecheck/results.json; a site is checked again after 30 days.
         Outcomes: working, moved (redirects to a different domain), parked (domain for sale or a
         registrar's holding page), gone (no DNS, refused, 404 or 410), error (other failures; tried again next run).
apply    Adds "Website" and "Website check" details to each place, for example
         "Not reachable as of 2026-11; last saved by the Internet Archive 2019-04-12".
A dead website is a hint that a place closed or was renamed. It is not proof: small places often let a
domain lapse while they stay open, and closed places sometimes keep a website for years.
"""
import json, os, re, socket, sys, time, threading, urllib.parse, urllib.request, urllib.robotparser
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "raw", "sitecheck") if os.path.isdir(os.path.join(ROOT, "data", "raw")) else "raw/sitecheck"
UA = "Mozilla/5.0 (compatible; decay-atlas-sitecheck/1.0; +https://myceliation.github.io/vap/)"
PARKED = re.compile(r"domain (is )?for sale|buy this domain|this domain (name )?(may be|is) for sale|parked (free|domain)|godaddy\.com/park|sedoparking|"
                    r"hugedomains|dan\.com|afternic|domain has expired|account suspended|this site can.t be reached|future home of|coming soon", re.I)
DATASET_HOSTS = re.compile(r"overturemaps|openstreetmap|wikidata|wikipedia|epa\.gov|nj\.gov|data\.|census|usgs|fdic|cms\.gov|nces|irs\.gov|github|google\.|reddit|archive\.org")
os.makedirs(OUT, exist_ok=True)


def norm_url(u):
    u = (u or "").strip()
    if not u or " " in u: return None
    if not re.match(r"https?://", u): u = "http://" + u
    p = urllib.parse.urlsplit(u)
    if not p.netloc or DATASET_HOSTS.search(p.netloc): return None
    return urllib.parse.urlunsplit((p.scheme, p.netloc.lower(), p.path or "/", "", ""))


def targets(paths, overture):
    import duckdb, math
    from scipy.spatial import cKDTree
    K = math.cos(math.radians(41.5)); xy = lambda a, o: (o * 111.32 * K, a * 110.57)
    toks = lambda s: set(re.findall(r"[a-z0-9]{3,}", (s or "").lower())) - {"the", "and", "inc", "llc", "near", "former", "closed"}
    ov = []
    for f in overture:
        ov += duckdb.connect().execute(f"SELECT name, lat, lon, web FROM read_parquet('{f}') WHERE web IS NOT NULL AND name IS NOT NULL").fetchall()
    tree = cKDTree([xy(a, o) for _, a, o, _ in ov]) if ov else None
    out = {}
    for p in paths:
        for s in json.load(open(p))["sites"]:
            url = norm_url((s.get("x") or {}).get("Website"))
            if not url and tree is not None and s.get("n"):
                tn = toks(s["n"])
                for j in tree.query_ball_point(xy(s["a"], s["o"]), 0.08):
                    if tn and len(tn & toks(ov[j][0])) >= max(1, min(2, len(tn))):
                        url = norm_url(ov[j][3]); break
            if url: out[s["i"]] = url
    json.dump(out, open(os.path.join(OUT, "targets.json"), "w"))
    print("places with a website:", len(out), "| distinct sites:", len(set(out.values())))


_host_lock = threading.Lock(); _host_last = {}
def polite(host):
    with _host_lock:
        wait = _host_last.get(host, 0) + 1.0 - time.time()
        _host_last[host] = time.time() + max(wait, 0)
    if wait > 0: time.sleep(wait)


_robots = {}
def allowed(url):
    p = urllib.parse.urlsplit(url); base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": UA})
            rp.parse(urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "replace").splitlines())
        except Exception: rp.parse([])
        _robots[base] = rp
    return _robots[base].can_fetch(UA, url)


def wayback(url):
    try:
        q = "https://archive.org/wayback/available?" + urllib.parse.urlencode({"url": url})
        d = json.load(urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": UA}), timeout=30))
        ts = ((d.get("archived_snapshots") or {}).get("closest") or {}).get("timestamp")
        return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}" if ts else ""
    except Exception: return None


def check_one(url):
    host = urllib.parse.urlsplit(url).netloc
    r = {"url": url, "checked": time.strftime("%Y-%m-%d")}
    try: socket.getaddrinfo(host.split(":")[0], None)
    except socket.gaierror: r["result"] = "gone"; r["why"] = "domain does not resolve"
    else:
        if not allowed(url): r["result"] = "skipped"; r["why"] = "robots.txt asks robots not to fetch the home page"
        else:
            polite(host)
            try:
                resp = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20)
                body = resp.read(200000).decode("utf-8", "replace"); final = resp.geturl()
                fh = urllib.parse.urlsplit(final).netloc.lower().removeprefix("www."); oh = host.removeprefix("www.")
                title = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
                r["title"] = re.sub(r"\s+", " ", title.group(1)).strip()[:120] if title else ""
                if PARKED.search(body[:20000]) or PARKED.search(r["title"]): r["result"] = "parked"
                elif fh != oh and not fh.endswith("." + oh) and not oh.endswith("." + fh): r["result"] = "moved"; r["to"] = final
                else: r["result"] = "working"
            except urllib.error.HTTPError as e:
                r["result"] = "gone" if e.code in (404, 410) else "working" if e.code in (401, 403, 429) else "error"; r["why"] = f"HTTP {e.code}"
            except Exception as e:
                msg = str(e); r["result"] = "gone" if re.search(r"refused|Name or service|nodename|getaddrinfo", msg) else "error"; r["why"] = msg[:120]
    if r["result"] in ("gone", "parked", "moved", "error"):
        wb = wayback(url)
        if wb is not None: r["archived"] = wb
    return r


def run(outdir, log=print, stop=lambda: False):
    """Harvest app entry point: check the sites in outdir/targets.json, write outdir/results.json."""
    global OUT
    OUT = outdir; os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(os.path.join(OUT, "targets.json")):
        raise RuntimeError("no targets.json in " + OUT + " (Claude puts it there after each build)")
    return check(log, stop)


def check(log=print, stop=lambda: False):
    T = json.load(open(os.path.join(OUT, "targets.json")))
    rp = os.path.join(OUT, "results.json")
    R = json.load(open(rp)) if os.path.exists(rp) else {}
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - 30 * 86400))
    todo = sorted({u for u in T.values() if u not in R or R[u].get("result") == "error" or R[u]["checked"] < cutoff})
    log(f"Website checks: {len(todo)} sites to check ({len(R)} already in the cache)")
    done = 0
    with ThreadPoolExecutor(8) as ex:
        for i in range(0, len(todo), 200):
            if stop(): break
            for r in ex.map(check_one, todo[i:i + 200]): R[r["url"]] = r; done += 1
            json.dump(R, open(rp, "w")); log(f"  website checks {done}/{len(todo)}")
    json.dump(R, open(rp, "w"))
    from collections import Counter
    c = dict(Counter(r["result"] for r in R.values())); log("Website check results: " + ", ".join(f"{k} {v}" for k, v in c.items()))
    return c


def apply(paths):
    T = json.load(open(os.path.join(OUT, "targets.json"))) if os.path.exists(os.path.join(OUT, "targets.json")) else {}
    R = json.load(open(os.path.join(OUT, "results.json"))) if os.path.exists(os.path.join(OUT, "results.json")) else {}
    WORD = {"working": "Working", "moved": "Now goes to another website", "parked": "Domain parked or for sale", "gone": "Not reachable"}
    for p in paths:
        d = json.load(open(p)); n = 0
        for s in d["sites"]:
            u = T.get(s["i"])
            if not u: continue
            x = s.setdefault("x", {}); x["Website"] = u; r = R.get(u)
            if r and r["result"] in WORD:
                t = f"{WORD[r['result']]} as of {r['checked'][:7]}"
                if r.get("to"): t += f" ({urllib.parse.urlsplit(r['to']).netloc})"
                if r.get("archived"): t += f"; last saved by the Internet Archive {r['archived']}"
                elif r.get("archived") == "": t += "; never saved by the Internet Archive"
                x["Website check"] = t; n += 1
        json.dump(d, open(p, "w"), separators=(",", ":"), ensure_ascii=False)
        print(p, "website checks added:", n)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == "targets":
        ov = [a[i + 1] for i, v in enumerate(a) if v == "--overture"]
        targets([x for x in a[1:] if x.endswith(".json") and x not in ov], ov)
    elif a[0] == "check": check()
    elif a[0] == "apply": apply(a[1:])
