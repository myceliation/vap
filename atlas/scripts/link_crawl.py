#!/usr/bin/env python3
"""Link crawler: follows the pages the search sweep and news scan found out to the small sites they link to
(personal blogs, local history pages, explorer write-ups, photo collections), layer after layer, and keeps the ones
about abandoned, closed or demolished places.

How it works
  1. Seeds: every result link in search/search_results.csv, every news report link, and seeds.txt (one URL a line;
     add any blog or collection you find, such as antiquityechoes.blogspot.com). Each link gets a score from the
     words in its anchor text and address (abandoned, ruins, urbex, closed, demolished, ghost town, history...),
     plus a bonus for small-site hosts (Blogger, WordPress, Wix, Weebly, Neocities, personal domains) and old forums and message boards
     (phpBB, vBulletin, XenForo, ProBoards and the like) and for index
     pages (archive, locations, category, label, tag).
  2. The best-scoring link is read next. A page counts as relevant when its text has enough decay words. Relevant
     pages have their links scored and added; links from pages that are not relevant are dropped, so the crawl stays
     on topic and dies out on its own ("peters out") when pages stop being about decay.
  3. When the frontier is empty or the last 300 pages gave almost nothing, it reassesses: hosts are ranked by how
     many relevant pages they gave, the best hosts get a bigger page allowance, and their skipped links are put back
     in. It runs up to --rounds rounds.
  4. From relevant pages it collects: coordinates written in the text (decimal degrees, degrees-minutes-seconds and the
     GPS forum style N39 51.400 W74 20.260) or in map links (including Boyd's maps) (Google Maps, OpenStreetMap,
     Bing, Apple) inside the map area; street addresses next to a status word (as the news scan does); and the
     page title as the place name.
Politeness: robots.txt is obeyed, one request per host every --host-delay seconds, social sites and big shops are
skipped, nothing behind a login is touched, and it stops when a site refuses (HTTP 403/429). It resumes where it
stopped (crawl/crawl_state.json).

Output, in the "crawl" folder beside search/:
  crawl_hits.json   places found, in the same form as sweep_hits.json (read by add_status.py and ne_regions.py)
  collections.csv   hosts ranked by relevant pages: blogs and collections worth a look by hand
  named_pages.json  relevant pages with no address or coordinates: title, site and state, matched by name to places
                    already on the map (most explorer write-ups leave the location out on purpose)
  pages.jsonl       every page read: address, title, host, depth, score, relevant or not

Usage: python link_crawl.py [--pages 3000] [--rounds 3] [--out folder]
"""
import argparse, csv, heapq, html, json, os, re, sys, time, urllib.parse, urllib.request, urllib.robotparser
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import news_scan as ns

S0, W0, N0, E0 = 37.8, -80.6, 52.0, -59.5
SKIP = re.compile(r"facebook\.|instagram\.|tiktok\.|twitter\.|//x\.com|pinterest\.|linkedin\.|discord\.|amazon\.|ebay\.|etsy\.|walmart\.|"
                  r"google\.com/(search|url|sorry)|accounts\.|login|signin|signup|/wp-admin|/feed/?$|\.(jpg|jpeg|png|gif|webp|mp4|mp3|zip|pdf|exe|dmg)(\?|$)|"
                  r"mailto:|javascript:|tel:|doubleclick|googleadservices|/share\?|/intent/|addtoany|wikipedia\.org/wiki/(Special|Talk|User|File):", re.I)
FORUM = re.compile(r"viewtopic\.php|showthread\.php|/threads?/|/forums?/|/topic/|index\.php\?topic=|/t/[\w-]+/\d+|/board/|/messages?/|/discussion/|phorum|ubbthreads|ezboard|proboards|forumotion", re.I)
SMALL = re.compile(r"blogspot\.|wordpress\.com|wixsite\.|weebly\.|neocities\.|tripod\.|angelfire\.|sites\.google\.|substack\.|tumblr\.|"
                   r"squarespace\.|webs\.com|jimdo|freewebs|homestead\.com|rootsweb|geocities|oocities|smugmug|flickr\.com/photos", re.I)
INDEX = re.compile(r"archive|locations|category|categories|label|/tag/|/tags/|index|sitemap|list|explore|places|gallery|albums?|search\?label", re.I)
TOPIC = re.compile(r"abandon|derelict|ruin|urbex|urban explor|decay|forgotten|ghost town|ghost sign|closed|shuttered|demolish|razed|condemned|"
                   r"vacant|defunct|former|lost|history|historic|haunted|asylum|sanatorium|mill|factory|camp|estate|mansion|church|school|hospital|"
                   r"tunnel|bunker|nike|quarry|mine|railroad|trolley|amusement|drive-in|theat|motel|hotel|resort|lodge|farm", re.I)
STRONG = re.compile(r"abandon|derelict|in ruins|ruins of|urbex|urban explor|left to rot|decay|forgotten|ghost town|shuttered|demolished|"
                    r"slated for demolition|condemned|boarded up|overgrown|vandali|graffiti|caved in|collapsed|closed (?:in|its doors|for good|permanently)|"
                    r"permanently closed|sat vacant|vacant since|left vacant|no longer in use|fell into disrepair", re.I)
COORD = re.compile(r"(-?\d{2}\.\d{3,8})\s*[,;/ ]\s*(-?\d{2,3}\.\d{3,8})")
COORD_DMS = re.compile(r"(\d{2})°\s*(\d{1,2})['′]\s*([\d.]+)?[\"″]?\s*([NS])[,\s]+(\d{2,3})°\s*(\d{1,2})['′]\s*([\d.]+)?[\"″]?\s*([EW])")
MAPLINK = re.compile(r"(?:[?&](?:q|ll|query|center|daddr|destination|sll|cp|mlat)=|/@|/place/[^/]*/@|#map=\d+/)(-?\d{1,2}\.\d{3,})(?:,|%2C|~|&mlon=|/)\s*(-?\d{1,3}\.\d{3,})", re.I)
COORD_DDM = re.compile(r"\b([NS])\s?(\d{2})[\s.°]+(\d{1,2}\.\d{2,4})'?\s*,?\s*([EW])\s?0?(\d{2,3})[\s.°]+(\d{1,2}\.\d{2,4})")  # GPS forum style
HASHLINK = re.compile(r"#\d{1,2}(?:\.\d+)?/(-?\d{1,2}\.\d{3,})/(-?\d{1,3}\.\d{3,})")  # zoom/lat/lon map links (Boyd's maps, OSM-style viewers)
STATE_RX = {k: re.compile(r"\b(" + re.escape(v) + r"|" + k + r")\b") for k, v in {
    "NJ": "New Jersey", "NY": "New York", "PA": "Pennsylvania", "DE": "Delaware", "MD": "Maryland", "CT": "Connecticut", "RI": "Rhode Island",
    "MA": "Massachusetts", "VT": "Vermont", "NH": "New Hampshire", "ME": "Maine", "QC": "Quebec", "NB": "New Brunswick", "NS": "Nova Scotia"}.items()}


def inbox(la, lo):
    return S0 <= la <= N0 and W0 <= lo <= E0


def link_score(url, text):
    t = (text or "") + " " + urllib.parse.unquote(url).replace("-", " ").replace("_", " ")
    s = 2 * len(STRONG.findall(t)) + len(TOPIC.findall(t))
    if SMALL.search(url): s += 2
    if FORUM.search(url): s += 2  # old forums and message boards: hyperlocal knowledge that never moved to social media
    if INDEX.search(url) or INDEX.search(text or ""): s += 1
    return s


def links_of(page, base):
    out = []
    for m in re.finditer(r'(?is)<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', page):
        u = urllib.parse.urljoin(base, html.unescape(m.group(1)).strip())
        if not u.startswith("http") or SKIP.search(u): continue
        out.append((u.split("#")[0], ns.text_of(m.group(2))[:160]))
    return out


def label_before(text, i):
    """The words just before a coordinate, e.g. "Bear Swamp Hill:" in a forum post listing several spots."""
    seg = re.split(r"[\n.;|•]|\s{3,}|(?<=\d)\s", text[max(0, i - 70):i])[-1]
    seg = re.sub(r"^[\W\d]+|[:\-–=,\s(]+$", "", seg).strip()
    return seg if 3 <= len(seg) <= 60 and re.search(r"[A-Za-z]{3}", seg) else ""


def coords_in(page, text, labels=None):
    found = []
    for rx in (MAPLINK, HASHLINK, COORD):
        for m in rx.finditer(text if rx is COORD else page):
            try: la, lo = float(m.group(1)), float(m.group(2))
            except ValueError: continue
            if inbox(la, lo): found.append((round(la, 6), round(lo, 6)))
    for m in COORD_DDM.finditer(text):
        la = int(m.group(2)) + float(m.group(3)) / 60; lo = int(m.group(5)) + float(m.group(6)) / 60
        la, lo = (la if m.group(1) == "N" else -la), (-lo if m.group(4) == "W" else lo)
        if inbox(la, lo):
            found.append((round(la, 6), round(lo, 6)))
            if labels is not None: labels[found[-1]] = label_before(text, m.start())
    for m in COORD_DMS.finditer(text):
        la = int(m.group(1)) + int(m.group(2)) / 60 + float(m.group(3) or 0) / 3600
        lo = int(m.group(5)) + int(m.group(6)) / 60 + float(m.group(7) or 0) / 3600
        la, lo = (la if m.group(4) == "N" else -la), (-lo if m.group(8) == "W" else lo)
        if inbox(la, lo): found.append((round(la, 6), round(lo, 6)))
    return list(dict.fromkeys(found))[:12]


def state_of(text):
    c = Counter({k: len(rx.findall(text)) for k, rx in STATE_RX.items()})
    k, n = c.most_common(1)[0]
    return k if n else ""


def seeds_from(root):
    S = []
    for p in (os.path.join(root, "search", "search_results.csv"),):
        if os.path.exists(p):
            for r in csv.DictReader(open(p, encoding="utf-8")):
                if r.get("link", "").startswith("http"): S.append((r["link"], r.get("title", "") + " " + r.get("class", "")))
    for p in (os.path.join(root, "news", "news_hits.json"), os.path.join(root, "search", "sweep_hits.json")):
        if os.path.exists(p):
            for h in json.load(open(p, encoding="utf-8")).get("hits", []):
                for x in h.get("reports", []): S.append((x["link"], x.get("title", "")))
    for p in (os.path.join(HERE, "seeds.txt"), os.path.join(root, "seeds.txt")):
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                line = line.strip()
                if line.startswith("http"): S.append((line, "abandoned places collection"))
    return S


def run(out=None, pages=3000, rounds=3, host_delay=3.0, per_host=60, log=print, stop=lambda: False):
    root = os.path.dirname(os.path.abspath(out)) if out else HERE
    out = out or os.path.join(HERE, "crawl"); os.makedirs(out, exist_ok=True)
    st_p, hits_p, pg_p = os.path.join(out, "crawl_state.json"), os.path.join(out, "crawl_hits.json"), os.path.join(out, "pages.jsonl")
    st = json.load(open(st_p)) if os.path.exists(st_p) else {"seen": [], "front": [], "host_ok": {}, "host_n": {}, "parked": [], "round": 1, "blocked": []}
    seen = set(st["seen"]); front = [tuple(x) for x in st["front"]]; heapq.heapify(front)
    host_ok, host_n, blocked = Counter(st["host_ok"]), Counter(st["host_n"]), set(st["blocked"]); parked = st["parked"]
    old = json.load(open(hits_p))["hits"] if os.path.exists(hits_p) else []
    hits = {(h["addr"], h["kind"]): h for h in old}
    nm_p = os.path.join(out, "named_pages.json"); named = json.load(open(nm_p)) if os.path.exists(nm_p) else {}
    cache_p = os.path.join(out, "crawl_geocache.json"); cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    if not front and not seen:
        for u, t in seeds_from(root):
            if u not in seen and not SKIP.search(u): heapq.heappush(front, (-(link_score(u, t) + 3), 0, u, t))
        log(f"crawl: {len(front)} seed links")
    robots, last = {}, defaultdict(float)
    allow = lambda h: per_host * (1 + min(4, host_ok[h] // 3))  # hosts that keep giving relevant pages get more pages
    read = 0; recent = []
    pf = open(pg_p, "a", encoding="utf-8")

    def save():
        st.update(seen=sorted(seen), front=[list(x) for x in front], host_ok=dict(host_ok), host_n=dict(host_n), parked=parked[-20000:], blocked=sorted(blocked))
        json.dump(st, open(st_p, "w")); json.dump(cache, open(cache_p, "w")); json.dump(named, open(nm_p, "w"), indent=0)
        json.dump({"made": time.strftime("%Y-%m-%d"), "hits": list(hits.values())}, open(hits_p, "w"), indent=0)
        with open(os.path.join(out, "collections.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["host", "relevant pages", "pages read"])
            for h, n in host_ok.most_common(): w.writerow([h, n, host_n[h]])

    while read < pages and not stop():
        if not front or (len(recent) >= 300 and sum(recent[-300:]) < 6):
            if st["round"] >= rounds:
                log("crawl: nothing new is turning up; stopping"); break
            st["round"] += 1; recent = []
            good = {h for h, n in host_ok.items() if n >= 2}
            back = [x for x in parked if urllib.parse.urlparse(x[2]).netloc in good and x[2] not in seen]
            parked = [x for x in parked if x not in back]
            for x in back: heapq.heappush(front, tuple(x))
            log(f"crawl: round {st['round']}: {len(good)} productive hosts, {len(back)} of their links put back")
            if not front: break
        sc, depth, url, anchor = heapq.heappop(front)
        if url in seen: continue
        host = urllib.parse.urlparse(url).netloc.lower()
        if host in blocked: continue
        if host_n[host] >= allow(host):
            parked.append([sc, depth, url, anchor]); continue
        seen.add(url)
        if host not in robots:
            rp = urllib.robotparser.RobotFileParser(); rp.set_url(f"https://{host}/robots.txt")
            try: rp.read()
            except Exception: rp = None
            robots[host] = rp
        if robots[host] is not None and not robots[host].can_fetch(ns.UA, url): continue
        wait = host_delay - (time.time() - last[host])
        if wait > 0: time.sleep(wait)
        last[host] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ns.UA, "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=30) as r:
                if "html" not in (r.headers.get("Content-Type") or ""): continue
                page = r.read(3_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 429): blocked.add(host); log(f"crawl: {host} refused ({e.code}); leaving it alone")
            continue
        except Exception:
            continue
        read += 1; host_n[host] += 1
        tm = re.search(r"(?is)<title[^>]*>(.*?)</title>", page); title = ns.text_of(tm.group(1))[:200] if tm else anchor[:200]
        text = ns.text_of(page)
        strong = len(STRONG.findall(text)); rel = strong >= 3 or (strong >= 1 and STRONG.search(title or ""))
        recent.append(1 if rel else 0)
        L = [(u, t, link_score(u, t)) for u, t in links_of(page, url) if u not in seen]
        hub = sum(1 for *_, x in L if x >= 2) >= 5  # an index or archive page: a list of places even if its own text is short
        pf.write(json.dumps({"url": url, "title": title, "host": host, "depth": depth, "score": -sc, "relevant": bool(rel), "hub": hub}) + "\n")
        if (rel or hub or depth == 0) and depth < 6:
            for u, t, x in L:
                same = urllib.parse.urlparse(u).netloc.lower() == host
                x += 1 if same else 0
                if x >= (1 if same else 2): heapq.heappush(front, (-x, depth + (0 if same else 1), u, t))
        if not rel: continue
        host_ok[host] += 1
        stt = state_of(title + " " + text[:20000])
        named[url] = {"title": title, "host": host, "state": stt, "kind": next((k for k, rx in ns.KINDS if rx.search(text)), "")}
        name = re.split(r"\s[|\-–—:»]\s", title)[0].strip()[:120]
        kind = next((k for k, rx in ns.KINDS if rx.search(text)), "vacant")
        labs = {}
        for la, lo in coords_in(page, text, labs):
            h = hits.setdefault((f"{la},{lo}", "coords"), {"lat": la, "lon": lo, "addr": f"{la}, {lo}", "town": ns.town_from(title), "state": stt,
                                                           "kind": kind, "kinds": [kind], "date": "", "reports": [], "class": "", "name": labs.get((la, lo)) or name, "coords": True})
            if len(h["reports"]) < 5 and url not in [x["link"] for x in h["reports"]]:
                h["reports"].append({"date": "", "title": title, "link": url, "site": host, "kind": kind})
        if stt:
            for s in ns.sentences(text):
                if len(s) > 600: continue
                k2 = next((k for k, rx in ns.KINDS if rx.search(s)), None)
                if not k2: continue
                for m in ns.ADDR.finditer(s):
                    addr = re.sub(r"\s+", " ", m.group(1)).rstrip(".")
                    g = ns.geocode(addr, ns.town_from(title) or ns.town_from(s), stt, cache)
                    if not g or g == "error" or f", {stt}," not in g[2]: continue
                    h = hits.setdefault((g[2], k2), {"lat": round(g[0], 6), "lon": round(g[1], 6), "addr": g[2], "town": ns.town_from(s), "state": stt,
                                                     "kind": k2, "kinds": [k2], "date": "", "reports": [], "class": ""})
                    if len(h["reports"]) < 5 and url not in [x["link"] for x in h["reports"]]:
                        h["reports"].append({"date": "", "title": title, "link": url, "site": host, "kind": k2})
        if read % 25 == 0:
            save(); log(f"crawl: {read} pages read this run, {sum(host_ok.values())} relevant in all, {len(hits)} places, {len(front)} links waiting")
    save(); pf.close()
    log(f"crawl: done for now. {len(hits)} places; best hosts: " + ", ".join(h for h, _ in host_ok.most_common(8)))
    return list(hits.values())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pages", type=int, default=3000); ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--host-delay", type=float, default=3.0); ap.add_argument("--out", default=None)
    a = ap.parse_args()
    run(a.out, a.pages, a.rounds, a.host_delay)
