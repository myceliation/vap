"""Closed and demolished movie theaters from Cinema Treasures (cinematreasures.org), for the Decay Atlas
"Theaters, cinemas and drive-ins" category. Harvest app step "Closed theaters".

Cinema Treasures' robots.txt allows the theater lists (checked 5 December 2026). This reads only the public
state lists, which already carry each theater's name, address, status and map position, one page every few
seconds. Nothing else is taken: no photos, comments or descriptions. Each map card links back to the theater's page.

Output: <out>/cinema_treasures.json  [{id, name, address, status, lat, lon, screens, url}]
Resumes: pages already read are kept in <out>/pages.json.
"""
import html, json, os, re, time, urllib.request

UA = {"User-Agent": "decay-atlas/1.0 (https://myceliation.github.io/vap/; one request every 3 s)"}
BASE = "https://cinematreasures.org/theaters/"
PLACES = ["united-states/" + s for s in ("new-jersey", "new-york", "pennsylvania", "delaware", "maryland", "district-of-columbia",
                                         "connecticut", "rhode-island", "massachusetts", "vermont", "new-hampshire", "maine")] + \
         ["canada/" + s for s in ("quebec", "new-brunswick", "nova-scotia", "prince-edward-island", "newfoundland-and-labrador")]
STATUSES = ("closed", "demolished")
ROW = re.compile(r'<tr class="[^"]*theater[^"]*"([^>]*)>(.*?)</tr>', re.S)
ATTR = re.compile(r'data-([a-z]+)="([^"]*)"')
DELAY = 3.0


def get(url):
    for tries in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read().decode("utf-8", "replace")
        except Exception as e:
            if getattr(e, "code", 0) in (403, 404): raise
            time.sleep(15 * (tries + 1))
    raise RuntimeError("no answer from " + url)


def parse(page):
    out = []
    for attrs, body in ROW.findall(page):
        a = {k: html.unescape(v) for k, v in ATTR.findall(attrs)}
        if not a.get("id"): continue
        sc = re.search(r'<td class="screens">\s*(\d+)', body)
        st = re.search(r'<td class="status">\s*([^<]+?)\s*<', body)
        try: lat, lon = float(a.get("lat") or "nan"), float(a.get("lng") or "nan")
        except ValueError: lat = lon = float("nan")
        out.append({"id": a["id"], "name": a.get("name", ""), "address": re.sub(r"\s*<br>\s*", ", ", a.get("address", "")).strip(", "),
                    "status": (st.group(1) if st else a.get("category", "")).strip(), "lat": None if lat != lat else round(lat, 6),
                    "lon": None if lon != lon else round(lon, 6), "screens": int(sc.group(1)) if sc else None,
                    "url": "https://cinematreasures.org/theaters/" + a["id"]})
    return out


def run(out, log=print, stop=lambda: False):
    os.makedirs(out, exist_ok=True)
    pf = os.path.join(out, "pages.json")
    pages = json.load(open(pf, encoding="utf-8")) if os.path.exists(pf) else {}
    for place in PLACES:
        for status in STATUSES:
            n = 1
            while not stop():
                url = f"{BASE}{place}?status={status}&page={n}"
                if url not in pages:
                    try: page = get(url)
                    except Exception as e:
                        log(f"Theaters: {place} {status} page {n}: {e}"); break
                    rows = parse(page)
                    last = not re.search(rf"[?&]page={n + 1}\b", page)
                    pages[url] = {"rows": rows, "last": last}
                    json.dump(pages, open(pf, "w", encoding="utf-8"))
                    time.sleep(DELAY)
                rec = pages[url]
                if n == 1 or n % 10 == 0: log(f"Theaters: {place} {status} page {n} ({len(rec['rows'])} theaters)")
                if rec["last"] or not rec["rows"]: break
                n += 1
    seen, allr = set(), []
    for rec in pages.values():
        for r in rec["rows"]:
            if r["id"] in seen: continue
            seen.add(r["id"]); allr.append(r)
    json.dump(allr, open(os.path.join(out, "cinema_treasures.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    log(f"Theaters: {len(allr)} closed or demolished theaters saved ({sum(1 for r in allr if r['lat'] is not None)} with a map position)")
    return allr


if __name__ == "__main__":
    import sys
    run(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "theaters"))
