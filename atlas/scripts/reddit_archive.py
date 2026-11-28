"""Reddit posts about abandoned places, from public Reddit archives instead of the Reddit API (no account or key).

Sources, tried in this order for each subreddit:
  Arctic Shift  https://arctic-shift.photon-reddit.com  - full Reddit archive from 2005 on, built from the Pushshift
                dumps and its own collection; it keeps posts that were later deleted or removed.
  PullPush      https://pullpush.io - the community replacement for the Pushshift API.
Each subreddit is read newest to oldest, 100 posts per request, one request a second. Only the title, date, flair,
score, link and post id are kept; user names and post text are not stored.
Output: reddit_posts.csv (one row per post) and reddit_subs.json (posts per subreddit, for checking which exist).
Usage: python reddit_archive.py --out reddit [--subs urbexnj,AbandonedNJ] [--since 2005-01-01]"""
import argparse, csv, json, os, sys, time, urllib.parse, urllib.request, datetime as dt
UA = {"User-Agent": "decay-atlas-reddit-archive/1.0 (+https://myceliation.github.io/vap/)"}
SUBS = ("urbexnj AbandonedNJ njurbex newjersey urbexnyc AbandonedNYC UrbexNY upstate_urbex urbexpa AbandonedPennsylvania PhillyUrbex "
        "pittsburghurbex urbexmaryland BaltimoreUrbex urbexnewengland NewEnglandUrbex AbandonedNewEngland urbexCT MassUrbex urbexmaine "
        "urbexvermont urbexnh UrbexQuebec urbexmtl AbandonedMontreal AbandonedCanada urbanexploration urbex AbandonedPorn abandoned "
        "ghosttowns AbandonedHouses AbandonedMalls deadmalls abandonedpools UrbexPhotography").split()
# general subs are filtered to posts whose title names a place in the Northeast
BROAD = {s.lower() for s in "newjersey urbanexploration urbex AbandonedPorn abandoned ghosttowns AbandonedHouses AbandonedMalls deadmalls abandonedpools UrbexPhotography AbandonedCanada".split()}
REGION_WORDS = ("New Jersey|NJ|N.J.|Jersey|Pine Barrens|Philadelphia|Philly|Pennsylvania|PA|Poconos|Pittsburgh|Scranton|Wilkes-Barre|Allentown|Reading|Erie|"
                "Harrisburg|Catskills|Adirondack|Hudson Valley|New York|NY|NYC|Brooklyn|Bronx|Queens|Staten Island|Long Island|Buffalo|Rochester|Syracuse|"
                "Albany|Utica|Binghamton|Delaware|Wilmington|Maryland|MD|Baltimore|Connecticut|CT|Hartford|New Haven|Bridgeport|Rhode Island|Providence|"
                "Massachusetts|Mass|Boston|Worcester|Springfield|Lowell|Fall River|New Bedford|Vermont|VT|New Hampshire|NH|Maine|Portland, ME|Bangor|"
                "New England|Quebec|Québec|Montreal|Montréal|New Brunswick|Nova Scotia|Halifax|Prince Edward Island|PEI|Washington DC|D.C.")
import re
RX = re.compile(r"\b(" + REGION_WORDS.replace(".", r"\.") + r")\b")
FIELDS = ["id", "subreddit", "title", "created", "flair", "score", "comments", "permalink", "link_url", "source"]


def getj(u):
    for i in range(6):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90))
        except Exception as e:
            if getattr(e, "code", 0) == 400: return {"data": []}
            time.sleep(10 * (i + 1))  # 422 means the archive timed out; wait and try again
    return None


def arctic(sub, since, log, stop):
    out, before = [], None
    while not stop():
        q = {"subreddit": sub, "limit": 100, "sort": "desc", "after": since, "fields": "id,title,created_utc,link_flair_text,score,num_comments,url"}
        if before: q["before"] = before
        d = getj("https://arctic-shift.photon-reddit.com/api/posts/search?" + urllib.parse.urlencode(q))
        if d is None: return None
        rows = d.get("data") or []
        if not rows: break
        out += rows; before = int(min(float(r["created_utc"]) for r in rows))
        if len(rows) < 100: break
        if len(out) % 1000 == 0: log(f"  r/{sub}: {len(out)} posts so far")
        time.sleep(1)
    return out


KEYWORDS = ["abandoned", "urbex", "derelict", "demolished", "demolition", "ruins", "ghost town", "vacant", "condemned", "shuttered", "decaying"]


def arctic_keywords(sub, since, log, stop):
    """Large general subreddits: title searches year by year (the archive times out on whole-history searches)."""
    out = {}
    for y in range(max(2006, int(since[:4])), dt.date.today().year + 1):
        for kw in KEYWORDS:
            if stop(): return list(out.values())
            before = f"{y + 1}-01-01"
            while True:
                q = {"subreddit": sub, "title": kw, "after": f"{y}-01-01", "before": before, "limit": 100, "sort": "desc",
                     "fields": "id,title,created_utc,link_flair_text,score,num_comments,url"}
                d = getj("https://arctic-shift.photon-reddit.com/api/posts/search?" + urllib.parse.urlencode(q))
                rows = (d or {}).get("data") or []
                for r in rows: out[r["id"]] = r
                time.sleep(1.2)
                if len(rows) < 100: break
                before = int(min(float(r["created_utc"]) for r in rows))
        log(f"  r/{sub}: {y} done, {len(out)} posts")
    return list(out.values())


def pullpush(sub, since, log, stop):
    out, before = [], None
    since_ts = int(dt.datetime.fromisoformat(since).timestamp())
    while not stop():
        q = {"subreddit": sub, "size": 100, "sort": "desc", "sort_type": "created_utc", "after": since_ts}
        if before: q["before"] = before
        d = getj("https://api.pullpush.io/reddit/search/submission/?" + urllib.parse.urlencode(q))
        if d is None: return None
        rows = d.get("data") or []
        if not rows: break
        out += rows; before = int(min(float(r["created_utc"]) for r in rows))
        if len(rows) < 100: break
        time.sleep(1.5)
    return out


def run(out, subs=None, since="2005-01-01", log=print, stop=lambda: False, workers=3):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    os.makedirs(out, exist_ok=True)
    cp, jp = os.path.join(out, "reddit_posts.csv"), os.path.join(out, "reddit_subs.json")
    counts = json.load(open(jp)) if os.path.exists(jp) else {}
    rows = {r["id"]: r for r in csv.DictReader(open(cp, encoding="utf-8"))} if os.path.exists(cp) else {}
    lock = threading.Lock()

    def save():
        with open(cp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(sorted(rows.values(), key=lambda r: r["created"], reverse=True))
        json.dump(counts, open(jp, "w"), indent=1)

    def one(sub):
        if stop() or sub in counts: return  # subreddits already read are skipped; delete reddit_subs.json to read all again
        try:
            src = "arctic-shift"
            got = arctic_keywords(sub, since, log, stop) if sub.lower() in BROAD else arctic(sub, since, log, stop)
            if got is None:  # the archive did not answer; an empty list means the subreddit has no posts there
                src = "pullpush"; got = pullpush(sub, since, log, stop) or []
        except Exception as e:
            log(f"r/{sub}: stopped ({e})"); return
        broad = sub.lower() in BROAD and sub.lower() not in ("newjersey",); kept = 0
        with lock:
            for r in got:
                t = (r.get("title") or "").strip()
                if broad and not RX.search(t): continue
                rows[r["id"]] = {"id": r["id"], "subreddit": sub, "title": t,
                                 "created": dt.datetime.fromtimestamp(int(float(r["created_utc"])), dt.timezone.utc).strftime("%Y-%m-%d"),
                                 "flair": r.get("link_flair_text") or "", "score": r.get("score", ""), "comments": r.get("num_comments", ""),
                                 "permalink": f"https://www.reddit.com/r/{sub}/comments/{r['id']}/", "link_url": r.get("url") or "", "source": src}
                kept += 1
            if not stop(): counts[sub] = {"posts": len(got), "kept": kept, "source": src}
            save()
        log(f"r/{sub}: {len(got)} posts in the archive, {kept} kept")
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(one, subs or SUBS))
    log(f"{len(rows)} posts in {cp}")
    return list(rows.values())


def context(out, log=print, stop=lambda: False, limit=None):
    """Post text and comments for every collected post, for add_reddit.py to read place clues from.
    Saved to reddit_context.jsonl (one line per post: id and text). This file stays on your computer; the map
    shows only post titles and links. Resumes where it stopped."""
    cp, xp = os.path.join(out, "reddit_posts.csv"), os.path.join(out, "reddit_context.jsonl")
    posts = list(csv.DictReader(open(cp, encoding="utf-8"))) if os.path.exists(cp) else []
    have = set()
    if os.path.exists(xp):
        for line in open(xp, encoding="utf-8"):
            try: have.add(json.loads(line)["id"])
            except Exception: pass
    todo = [p["id"] for p in posts if p["id"] not in have][:limit]
    log(f"post text and comments: {len(todo)} posts to read ({len(have)} done before)")
    with open(xp, "a", encoding="utf-8") as f:
        for i in range(0, len(todo), 100):
            if stop(): break
            ids = todo[i:i + 100]
            d = getj("https://arctic-shift.photon-reddit.com/api/posts/ids?" + urllib.parse.urlencode({"ids": ",".join(ids), "fields": "id,selftext"})) or {}
            body = {r["id"]: (r.get("selftext") or "") for r in (d.get("data") or [])}
            for pid in ids:
                if stop(): break
                c = getj("https://arctic-shift.photon-reddit.com/api/comments/search?" + urllib.parse.urlencode(
                    {"link_id": pid, "limit": 100, "fields": "body"})) or {}
                text = " ".join([body.get(pid, "")] + [x.get("body") or "" for x in (c.get("data") or [])])
                text = re.sub(r"\s+", " ", text).replace("[deleted]", "").replace("[removed]", "").strip()
                f.write(json.dumps({"id": pid, "text": text[:6000]}) + "\n"); f.flush()
                time.sleep(0.8)
            log(f"  read {min(i + 100, len(todo))} of {len(todo)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="reddit"); ap.add_argument("--subs"); ap.add_argument("--since", default="2005-01-01")
    ap.add_argument("--context", action="store_true", help="also read each post's text and comments for place clues (slow: about 1 post a second)")
    ap.add_argument("--context-only", action="store_true", help="skip collecting posts; only read text and comments")
    a = ap.parse_args()
    if not a.context_only:
        run(a.out, [s.strip() for s in a.subs.split(",")] if a.subs else None, a.since, log=lambda m: print(m, flush=True))
    if a.context or a.context_only:
        context(a.out, log=lambda m: print(m, flush=True))
