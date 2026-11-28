"""Build the list of Northeast news outlets (newspapers and news websites) from Wikipedia: every article in the
"Newspapers published in <state>" categories (two levels of subcategories), with the website from its infobox.
Outlets with a closing date in the infobox are left out. Output: news_outlets.json next to this script, used by
news_scan.py (sites that offer the WordPress API) and search_sweep.py (site: searches for all of them)."""
import json, os, re, time, urllib.parse, urllib.request
UA = {"User-Agent": "decay-atlas/1.0 (https://myceliation.github.io/vap/)"}
W = "https://en.wikipedia.org/w/api.php?"
PLACES = {"NJ": ["New Jersey"], "NY": ["New York (state)", "New York City"], "PA": ["Pennsylvania"], "DE": ["Delaware"], "MD": ["Maryland"],
          "DC": ["Washington, D.C."], "CT": ["Connecticut"], "RI": ["Rhode Island"], "MA": ["Massachusetts"], "VT": ["Vermont"], "NH": ["New Hampshire"],
          "ME": ["Maine"], "QC": ["Quebec"], "NB": ["New Brunswick"], "NS": ["Nova Scotia"], "PE": ["Prince Edward Island"]}


def api(**p):
    p.update(format="json", formatversion=2); time.sleep(1.2)
    for i in range(6):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(W + urllib.parse.urlencode(p), headers=UA), timeout=60))
        except Exception as e: print("retry", e); time.sleep(15 * (i + 1))
    return {}


def members(cat, depth):
    pages, cont = [], {}
    while True:
        d = api(action="query", list="categorymembers", cmtitle="Category:" + cat, cmlimit=500, cmtype="page|subcat", **cont)
        for m in d.get("query", {}).get("categorymembers", []):
            if m["ns"] == 14 and depth > 0 and not re.search(r"[Dd]efunct|[Ff]ormer|[Ss]tudent|[Cc]ollege|[Uu]niversity|people|[Ee]ditors|[Jj]ournalists", m["title"]):
                pages += members(m["title"].split(":", 1)[1], depth - 1)
            elif m["ns"] == 0: pages.append(m["title"])
        if "continue" not in d: return pages
        cont = d["continue"]


def site_of(text):
    m = re.search(r"\|\s*(?:website|url|homepage)\s*=\s*(.+)", text)
    if not m: return None
    v = m.group(1)
    u = re.search(r"https?://[^\s|\]}<]+", v) or re.search(r"\{\{\s*URL\s*\|\s*([^|}]+)", v, re.I)
    if not u: return None
    u = u.group(1) if u.lastindex else u.group(0)
    if not u.startswith("http"): u = "https://" + u.strip()
    host = urllib.parse.urlparse(u).netloc.lower()
    return host.removeprefix("www.") if host else None


OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "news_outlets.json")
out = json.load(open(OUT)) if os.path.exists(OUT) else []  # adds to the list; never drops outlets already on it
seen = {o["site"] for o in out}
for st, names in PLACES.items():
    titles = []
    for n in names: titles += members(f"Newspapers published in {n}", 2)
    titles = sorted(set(titles))
    for i in range(0, len(titles), 40):
        d = api(action="query", prop="revisions", rvprop="content", rvslots="main", titles="|".join(titles[i:i + 40]))
        for p in d.get("query", {}).get("pages", []):
            t = (p.get("revisions") or [{}])[0].get("slots", {}).get("main", {}).get("content", "")
            if re.search(r"\|\s*(ceased publication|ceased_publication|closed|dissolved)\s*=\s*\S", t): continue
            h = site_of(t)
            if not h or h in seen or re.search(r"facebook|twitter|instagram|archive\.org|newspapers\.com|wikipedia|google|youtube|loc\.gov|nytimes\.com|wsj\.com|usatoday\.com", h): continue
            seen.add(h); out.append({"name": p["title"], "site": h, "state": st})
    print(st, sum(1 for o in out if o["state"] == st), flush=True)
    json.dump(out, open(OUT, "w"), indent=0)  # saved after each state, so a stopped run keeps what it found
print("outlets", len(out))
