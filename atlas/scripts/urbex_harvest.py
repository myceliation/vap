"""Urbex Harvest - collect Reddit post titles, YouTube video lists and local news reports about abandoned,
vacant and demolished places for the Decay Atlas.

Runs on your own PC with your own free credentials:
  - Reddit Data API through PRAW. Since Nov 2025 new credentials need Reddit's
    approval under its Responsible Builder Policy; keys issued before then still work.
  - optional: Brave Search API ($5 of monthly credit covers ~1,000 queries) for
    "site:reddit.com/r/..." queries. Capped below that by default.
  - optional: YouTube Data API v3 key (free, 10,000 units a day; one channel's full upload
    list costs about 1 unit per 50 videos) to list every video on channels you name.
  Any one source is enough; leave the others blank.

Output: urbex_posts.csv (one row per post) and youtube_videos.csv (one row per video,
with any coordinates found in the description) for the Decay Atlas pipeline.
Python 3.9+; Tkinter ships with the Windows installer.
"""
import csv, json, os, queue, re, subprocess, sys, threading, time, datetime as dt
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, "urbex_harvest_settings.json")

DEFAULT_SUBS = ("urbexnj, AbandonedNJ, njurbex, newjersey, urbexnyc, AbandonedNYC, UrbexNY, upstate_urbex, urbexpa, AbandonedPennsylvania, "
                "PhillyUrbex, pittsburghurbex, urbexmaryland, BaltimoreUrbex, urbexnewengland, NewEnglandUrbex, AbandonedNewEngland, "
                "urbexCT, MassUrbex, urbexmaine, urbexvermont, urbexnh, UrbexQuebec, urbexmtl, AbandonedMontreal, AbandonedCanada, "
                "urbanexploration, urbex, AbandonedPorn, abandoned, ghosttowns, AbandonedHouses")
DEFAULT_REGIONS = ("New Jersey, NJ, Pine Barrens, Philadelphia, Pennsylvania, PA, Poconos, Pittsburgh, Scranton, Catskills, Adirondacks, "
                   "Hudson Valley, New York, NY, Buffalo, Rochester, Syracuse, Staten Island, Delaware, Maryland, Baltimore, "
                   "Connecticut, Rhode Island, Massachusetts, Boston, Vermont, New Hampshire, Maine, New England, "
                   "Quebec, Montreal, New Brunswick, Nova Scotia, Prince Edward Island, Sullivan County, Ulster County")
DEFAULT_KEYWORDS = ("hospital, asylum, psychiatric, sanatorium, school, church, prison, jail, factory, mill, "
                    "mansion, estate, hotel, resort, motel, camp, scout, ymca, amusement, park, zoo, theater, "
                    "theatre, mall, bunker, nike, radar, military, fort, mine, quarry, power plant, station, "
                    "railroad, tunnel, bridge, farm, house, village, ghost town, ruins, campus, lab")
BROAD_SUBS = {"urbanexploration", "urbex", "abandonedporn", "abandoned", "ghosttowns", "abandonedhouses", "abandonedcanada", "newjersey"}  # filtered to the region terms

STEPS = ["Check packages", "Reddit archives (no account)", "Reddit API (unused)", "Reddit keyword search (unused)",
         "Brave API (unused)", "YouTube channels (optional)", "News sites (optional)", "Search sweep (optional)", "Link crawl (optional)",
         "Website checks (optional)", "Documents (optional)", "Town lists (optional)", "Historic records (optional)", "Closed theaters (optional)", "Write CSV"]
# Files the cloud build cannot fetch (the sites refuse automated requests). Open each in your browser, save it,
# and put it in the "by_hand" folder next to this app; send the folder along with the CSVs.
BY_HAND = [
    ("Walpack and Tocks Island property survey (Army Corps, DTIC ADA144721)", "https://apps.dtic.mil/sti/tr/pdf/ADA144721.pdf"),
    ("US Marshals: forfeited real estate for sale", "https://www.usmarshals.gov/what-we-do/asset-forfeiture/sales"),
    ("Treasury forfeited property auctions (real estate)", "https://www.treasury.gov/auctions/treasury/rp/"),
    ("New England Lost Ski Areas Project: state lists", "https://www.nelsap.org/"),
    ("Parsippany-Troy Hills Planning Board agendas and redevelopment resolutions", "https://www.parsippany.net/AgendaCenter"),
]
DEFAULT_CHANNELS = "@walkingcam1"
YT_FIELDS = ["video_id", "channel", "title", "published", "url", "coords", "description_start"]
COORD = re.compile(r"(-?\d{1,2}\.\d{3,})\s*[,;/ ]\s*(-?\d{2,3}\.\d{3,})")
COLORS = {"idle": "#b9b6ad", "run": "#e0a800", "ok": "#2f8a3e", "skip": "#7f8c99", "fail": "#c4262e"}
FIELDS = ["id", "subreddit", "title", "created", "flair", "score", "comments", "permalink", "link_url",
          "text_start", "source", "matched_query"]


def split(s):
    return [x.strip() for x in s.split(",") if x.strip()]


class App:
    def __init__(self, root):
        self.root = root
        root.title("Urbex Harvest")
        root.geometry("780x1000")
        self.q = queue.Queue()
        self.vars = {}
        self.stop = threading.Event()
        s = self.load()
        frm = ttk.Frame(root, padding=14)
        frm.pack(fill="both", expand=True)

        def row(label, key, default="", show=None, width=70):
            ttk.Label(frm, text=label).pack(anchor="w", pady=(6, 0))
            v = tk.StringVar(value=s.get(key, default))
            ttk.Entry(frm, textvariable=v, width=width, show=show).pack(fill="x")
            self.vars[key] = v

        self.vars["client_id"] = tk.StringVar(value=""); self.vars["client_secret"] = tk.StringVar(value=""); self.vars["username"] = tk.StringVar(value="")
        self.rarch = tk.BooleanVar(value=s.get("rarch", True))
        ttk.Checkbutton(frm, text="Reddit archives: every post in the subreddits below, deleted ones included, plus their text and comments for place clues (Arctic Shift and PullPush; no account; several hours, resumes)",
                        variable=self.rarch).pack(anchor="w", pady=(6, 0))
        row("YouTube Data API key (optional; console.cloud.google.com, enable YouTube Data API v3)", "yt_key", show="•")
        row("YouTube channels (handles or channel IDs, comma separated)", "yt_channels", DEFAULT_CHANNELS)
        row("Subreddits", "subs", DEFAULT_SUBS)
        row("Region terms (posts in broad subreddits must mention one)", "regions", DEFAULT_REGIONS)
        row("Keywords to search", "keywords", DEFAULT_KEYWORDS)
        self.news = tk.BooleanVar(value=s.get("news", True))
        ttk.Checkbutton(frm, text="Scan local news sites for demolished, vacant and closing buildings (no key needed; takes 20-60 minutes)",
                        variable=self.news).pack(anchor="w", pady=(8, 0))
        row("Extra news sites file (optional; one 'url,town,state' per line)", "news_sites", "")
        self.sweep = tk.BooleanVar(value=s.get("sweep", False))
        ttk.Checkbutton(frm, text="Search sweep: every building class in every county through search engines (free; resumes where it stopped)",
                        variable=self.sweep).pack(anchor="w", pady=(8, 0))
        self.crawl = tk.BooleanVar(value=s.get("crawl", False))
        ttk.Checkbutton(frm, text="Link crawl: follow the sweep and news results out to small blogs and collections, layer by layer (resumes)",
                        variable=self.crawl).pack(anchor="w", pady=(8, 0))
        row("Most pages to read this run (one per site every 3 seconds; 3000 is about 3 hours)", "crawl_pages", "3000", width=10)
        self.sites = tk.BooleanVar(value=s.get("sites", True))
        ttk.Checkbutton(frm, text="Website checks: open the home page of every mapped place that has a website, and ask the Internet Archive when it was last saved",
                        variable=self.sites).pack(anchor="w", pady=(8, 0))
        self.lists = tk.BooleanVar(value=s.get("lists", True))
        ttk.Checkbutton(frm, text="Town lists: read new OPRA replies in data\\raw\\vap_mail_2026 (text recognition for scans), place them on the VAP map",
                        variable=self.lists).pack(anchor="w", pady=(8, 0))
        self.hist = tk.BooleanVar(value=s.get("hist", True))
        ttk.Checkbutton(frm, text="Historic records: look up old photos, postcards and records for mapped places (DPLA and Smithsonian; keys stay on this PC)",
                        variable=self.hist).pack(anchor="w", pady=(8, 0))
        row("Most places to look up this run (about 1,500 an hour)", "hist_max", "3000", width=10)
        self.cine = tk.BooleanVar(value=s.get("cine", True))
        ttk.Checkbutton(frm, text="Closed theaters: closed and demolished movie theaters from Cinema Treasures (about 40 minutes the first time; resumes)",
                        variable=self.cine).pack(anchor="w", pady=(8, 0))
        self.docs = tk.BooleanVar(value=s.get("docs", True))
        ttk.Checkbutton(frm, text="Documents: download the reports listed in docs_wanted.txt that are not saved yet (for example the Walpack survey)",
                        variable=self.docs).pack(anchor="w", pady=(8, 0))
        row("Sweep engine: ddgs (built in) or the address of your SearXNG server", "sweep_backend", "ddgs")
        row("Sweep states and provinces (blank = the whole map; or for example NJ,PA,NY)", "sweep_states", "")
        row("Most searches this run (one every 6-9 seconds; 500 is about an hour)", "sweep_limit", "500", width=10)
        hb = ttk.Frame(frm); hb.pack(fill="x", pady=(6, 0))
        ttk.Button(hb, text="Open pages to save by hand", command=self.open_by_hand).pack(side="left")
        ttk.Button(hb, text="Update news outlet list", command=self.update_outlets).pack(side="left", padx=6)
        ttk.Label(hb, text="  Save each file into the by_hand folder next to this app.").pack(side="left")

        out = ttk.Frame(frm); out.pack(fill="x", pady=(8, 0))
        ttk.Label(out, text="Output CSV").pack(side="left")
        self.vars["out"] = tk.StringVar(value=s.get("out", os.path.join(HERE, "urbex_posts.csv")))
        ttk.Entry(out, textvariable=self.vars["out"]).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(out, text="Browse", command=self.browse).pack(side="left")
        self.remember = tk.BooleanVar(value=s.get("remember", True))
        ttk.Checkbutton(frm, text="Remember these settings on this PC (keys stored in plain text next to the app)",
                        variable=self.remember).pack(anchor="w", pady=6)

        lights = ttk.Frame(frm); lights.pack(fill="x", pady=6)
        self.dots = []
        for i, name in enumerate(STEPS):
            f = ttk.Frame(lights); f.grid(row=i // 3, column=i % 3, sticky="w", padx=6, pady=3)
            c = tk.Canvas(f, width=16, height=16, highlightthickness=0); c.pack(side="left")
            dot = c.create_oval(2, 2, 14, 14, fill=COLORS["idle"], outline="")
            ttk.Label(f, text=f"{i + 1}. {name}").pack(side="left", padx=4)
            self.dots.append((c, dot))

        btns = ttk.Frame(frm); btns.pack(fill="x", pady=4)
        self.run_btn = ttk.Button(btns, text="Run", command=self.start); self.run_btn.pack(side="left")
        ttk.Button(btns, text="Stop", command=self.stop.set).pack(side="left", padx=6)
        self.count = ttk.Label(btns, text="0 posts"); self.count.pack(side="right")

        self.log = tk.Text(frm, height=12, wrap="word"); self.log.pack(fill="both", expand=True, pady=(6, 0))
        self.say("Fill in your Reddit app credentials, then Run. Status lights show each step.")
        root.after(150, self.pump)

    # ---------- ui helpers (thread-safe through the queue)
    def say(self, msg): self.q.put(("log", msg))
    def light(self, i, state): self.q.put(("light", (i, state)))

    def pump(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.log.insert("end", time.strftime("%H:%M:%S  ") + val + "\n"); self.log.see("end")
                elif kind == "light":
                    c, dot = self.dots[val[0]]; c.itemconfig(dot, fill=COLORS[val[1]])
                elif kind == "count":
                    self.count.config(text=f"{val} posts")
                elif kind == "done":
                    self.run_btn.config(state="normal")
                    if val: messagebox.showinfo("Urbex Harvest", val)
                elif kind == "error":
                    self.run_btn.config(state="normal"); messagebox.showerror("Urbex Harvest", val)
        except queue.Empty:
            pass
        self.root.after(150, self.pump)

    def open_by_hand(self):
        import webbrowser
        os.makedirs(os.path.join(HERE, "by_hand"), exist_ok=True)
        for name, url in BY_HAND:
            self.say(f"Opening: {name}"); webbrowser.open(url)
        try: os.startfile(os.path.join(HERE, "by_hand"))
        except Exception: pass

    def update_outlets(self):
        """Adds outlets from Wikipedia's newspaper categories to news_outlets.json (runs build_outlets.py; about 20 minutes)."""
        def go():
            self.say("Updating the news outlet list from Wikipedia...")
            r = subprocess.run([sys.executable, os.path.join(HERE, "build_outlets.py")], capture_output=True, text=True, cwd=HERE)
            self.say((r.stdout or r.stderr)[-600:])
        threading.Thread(target=go, daemon=True).start()

    def browse(self):
        p = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if p: self.vars["out"].set(p)

    def load(self):
        try:
            with open(SETTINGS, encoding="utf-8") as f: return json.load(f)
        except Exception:
            return {}

    def save(self):
        if not self.remember.get():
            if os.path.exists(SETTINGS): os.remove(SETTINGS)
            return
        d = {k: v.get() for k, v in self.vars.items()}; d["remember"] = True; d["news"] = self.news.get(); d["sweep"] = self.sweep.get(); d["rarch"] = self.rarch.get(); d["sites"] = self.sites.get(); d["docs"] = self.docs.get(); d["lists"] = self.lists.get(); d["hist"] = self.hist.get(); d["cine"] = self.cine.get(); d["crawl"] = self.crawl.get()
        with open(SETTINGS, "w", encoding="utf-8") as f: json.dump(d, f, indent=1)

    # ---------- run
    def start(self):
        cfg = {k: v.get().strip() for k, v in self.vars.items()}
        cfg["news"] = self.news.get(); cfg["sweep"] = self.sweep.get(); cfg["rarch"] = self.rarch.get()
        try:
            sys.path.insert(0, HERE); from keys import key as _key      # shared key file, Documents\Claude\api-keys.json
            cfg["yt_key"] = cfg.get("yt_key") or _key("YOUTUBE_KEY")
        except Exception: pass
        cfg["crawl"] = self.crawl.get(); cfg["sites"] = self.sites.get(); cfg["docs"] = self.docs.get(); cfg["lists"] = self.lists.get(); cfg["hist"] = self.hist.get(); cfg["cine"] = self.cine.get()
        if not (cfg["client_id"] and cfg["client_secret"]) and not cfg.get("brave_key") and not cfg.get("yt_key") and not cfg["news"] and not cfg["sweep"] and not cfg["rarch"] and not cfg["crawl"] and not cfg["sites"] and not cfg["docs"] and not cfg["lists"] and not cfg["hist"] and not cfg["cine"]:
            messagebox.showwarning("Urbex Harvest", "Enter Reddit credentials, a Brave key or a YouTube key, or tick the news scan."); return
        self.save()
        self.stop.clear()
        for i in range(len(STEPS)): self.light(i, "idle")
        self.run_btn.config(state="disabled")
        threading.Thread(target=self.work, args=(cfg,), daemon=True).start()

    def work(self, cfg):
        posts = {}
        try:
            # 1 packages
            self.light(0, "run")
            need = []
            for mod in (("praw", "requests") if cfg.get("client_id") else ("requests",)):
                try: __import__(mod)
                except ImportError: need.append(mod)
            if need:
                self.say("Installing " + ", ".join(need) + " with pip…")
                r = subprocess.run([sys.executable, "-m", "pip", "install", "--user", *need], capture_output=True, text=True)
                if r.returncode != 0:
                    self.light(0, "fail"); self.q.put(("error", "pip install failed:\n" + r.stderr[-800:])); return
                import site, importlib; importlib.reload(site)
                sys.path.append(site.getusersitepackages())
            import requests
            if cfg.get("client_id"): import praw
            self.light(0, "ok")

            subs = split(cfg["subs"]); regions = [r.lower() for r in split(cfg["regions"])]
            kws = split(cfg["keywords"])
            use_reddit = bool(cfg["client_id"] and cfg["client_secret"])
            # 2 connect
            if not use_reddit:
                self.light(2, "skip"); self.light(3, "skip")
                if cfg.get("rarch") and not self.stop.is_set():
                    self.light(1, "run")
                    try:
                        sys.path.insert(0, HERE); import reddit_archive
                        rout = os.path.join(os.path.dirname(cfg["out"] or os.path.join(HERE, "x")), "reddit")
                        got = reddit_archive.run(rout, subs, log=self.say, stop=self.stop.is_set)
                        reddit_archive.context(rout, log=self.say, stop=self.stop.is_set)  # post text and comments, for place clues
                        self.say(f"Reddit archives: {len(got)} posts written to {rout}"); self.light(1, "ok")
                    except Exception as e:
                        self.say(f"Reddit archives stopped: {e}"); self.light(1, "fail")
                else:
                    self.light(1, "skip")
            else:
              self.light(1, "run")
              reddit = praw.Reddit(client_id=cfg["client_id"], client_secret=cfg["client_secret"],
                                   user_agent=f"windows:urbex-harvest:1.0 (by /u/{cfg['username'] or 'unknown'})",
                                   check_for_async=False)
              reddit.read_only = True
              try:
                  next(iter(reddit.subreddit("urbexnj").new(limit=1)))
              except Exception as e:
                  self.light(1, "fail"); self.q.put(("error", f"Could not reach Reddit with these credentials:\n{e}")); return
              self.light(1, "ok"); self.say("Connected to Reddit (read-only).")


              def keep(sub, p):
                  if sub.lower() not in BROAD_SUBS: return True
                  text = (p.title + " " + (getattr(p, "selftext", "") or "")[:1000]).lower()
                  return any(re.search(r"\b" + re.escape(r) + r"\b", text) for r in regions)

              def add(p, sub, source, query=""):
                  if p.id in posts or not keep(sub, p): return
                  posts[p.id] = {
                      "id": p.id, "subreddit": sub, "title": p.title,
                      "created": dt.datetime.fromtimestamp(p.created_utc, dt.timezone.utc).strftime("%Y-%m-%d"),
                      "flair": p.link_flair_text or "", "score": p.score, "comments": p.num_comments,
                      "permalink": "https://www.reddit.com" + p.permalink,
                      "link_url": "" if p.is_self else p.url,
                      "text_start": re.sub(r"\s+", " ", (p.selftext or ""))[:400],
                      "source": source, "matched_query": query}
                  if len(posts) % 25 == 0: self.q.put(("count", len(posts)))

              # 3 listings
              self.light(2, "run")
              live = []
              for sub in subs:  # names on the default list are best guesses; ones that do not exist are skipped
                  try: reddit.subreddit(sub).id; live.append(sub)
                  except Exception: self.say(f"r/{sub}: not found or private, skipped")
              subs = live
              for sub in subs:
                  if self.stop.is_set(): break
                  sr = reddit.subreddit(sub)
                  for name, gen in (("new", sr.new(limit=None)), ("top-all", sr.top(time_filter="all", limit=None)),
                                    ("hot", sr.hot(limit=None))):
                      try:
                          for p in gen:
                              if self.stop.is_set(): break
                              add(p, sub, name)
                      except Exception as e:
                          self.say(f"r/{sub} {name}: {e}")
                  self.say(f"r/{sub}: listings done, {len(posts)} posts so far.")
              self.light(2, "ok" if not self.stop.is_set() else "skip")

              # 4 keyword searches (gets past the ~1000-post listing cap)
              self.light(3, "run")
              for sub in subs:
                  if self.stop.is_set(): break
                  sr = reddit.subreddit(sub)
                  terms = kws if sub.lower() not in BROAD_SUBS else [f"{k} {r}" for r in split(cfg["regions"])[:6] for k in kws[:12]]
                  for t in terms:
                      if self.stop.is_set(): break
                      try:
                          for p in sr.search(t, sort="relevance", time_filter="all", limit=None):
                              add(p, sub, "search", t)
                      except Exception as e:
                          self.say(f"search '{t}' in r/{sub}: {e}")
                  self.say(f"r/{sub}: searches done, {len(posts)} posts so far.")
                  self.q.put(("count", len(posts)))
              self.light(3, "ok" if not self.stop.is_set() else "skip")

            # 5 Brave Search API (titles and links only)
            if cfg.get("brave_key") and not self.stop.is_set():
                self.light(4, "run"); n0 = len(posts); used = 0
                try: cap = int(cfg.get("brave_cap") or 900)
                except ValueError: cap = 900
                for sub in subs:
                    for k in kws:
                        if self.stop.is_set() or used >= cap: break
                        used += 1
                        qtext = f"site:reddit.com/r/{sub} {k}"
                        try:
                            r = requests.get("https://api.search.brave.com/res/v1/web/search",
                                             params={"q": qtext, "count": 20},
                                             headers={"X-Subscription-Token": cfg["brave_key"], "Accept": "application/json"},
                                             timeout=20)
                            if r.status_code == 429:
                                self.say("Brave rate limit reached; stopping this step."); break
                            r.raise_for_status()
                            for res in r.json().get("web", {}).get("results", []):
                                m = re.search(r"/comments/([a-z0-9]+)/", res.get("url", ""))
                                pid = m.group(1) if m else res.get("url")
                                if pid in posts: continue
                                posts[pid] = {"id": pid, "subreddit": sub, "title": res.get("title", ""), "created": "",
                                              "flair": "", "score": "", "comments": "", "permalink": res.get("url", ""),
                                              "link_url": "", "text_start": re.sub("<[^>]+>", "", res.get("description", ""))[:400],
                                              "source": "brave", "matched_query": qtext}
                        except Exception as e:
                            self.say(f"Brave '{qtext}': {e}")
                        time.sleep(0.6)  # stay under 2 requests per second
                self.say(f"Search API: {used} queries, added {len(posts) - n0} posts.")
                self.light(4, "ok")
            else:
                self.light(4, "skip")

            # 6 YouTube channel uploads (official API)
            videos = []
            if cfg.get("yt_key") and not self.stop.is_set():
                self.light(5, "run"); API = "https://www.googleapis.com/youtube/v3/"
                for ch in split(cfg.get("yt_channels", "")):
                    if self.stop.is_set(): break
                    try:
                        prm = {"part": "contentDetails,snippet", "key": cfg["yt_key"]}
                        prm.update({"id": ch} if ch.startswith("UC") else {"forHandle": ch if ch.startswith("@") else "@" + ch})
                        it = requests.get(API + "channels", params=prm, timeout=20).json().get("items", [])
                        if not it: self.say(f"YouTube: channel {ch} not found."); continue
                        up = it[0]["contentDetails"]["relatedPlaylists"]["uploads"]; title = it[0]["snippet"]["title"]; tok = None; n = 0
                        while not self.stop.is_set():
                            r = requests.get(API + "playlistItems", params={"part": "snippet", "playlistId": up, "maxResults": 50,
                                             "key": cfg["yt_key"], **({"pageToken": tok} if tok else {})}, timeout=20).json()
                            if "error" in r: self.say("YouTube: " + r["error"].get("message", "")); break
                            for v in r.get("items", []):
                                sn = v["snippet"]; desc = sn.get("description", ""); vid = sn["resourceId"]["videoId"]
                                videos.append({"video_id": vid, "channel": title, "title": sn.get("title", ""), "published": sn.get("publishedAt", "")[:10],
                                               "url": "https://www.youtube.com/watch?v=" + vid,
                                               "coords": "; ".join(f"{a},{b}" for a, b in COORD.findall(desc)),
                                               "description_start": re.sub(r"\s+", " ", desc)[:600]}); n += 1
                            tok = r.get("nextPageToken")
                            if not tok: break
                        self.say(f"YouTube {title}: {n} videos.")
                    except Exception as e:
                        self.say(f"YouTube {ch}: {e}")
                yout = os.path.join(os.path.dirname(cfg["out"] or os.path.join(HERE, "x")), "youtube_videos.csv")
                with open(yout, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.DictWriter(f, fieldnames=YT_FIELDS); w.writeheader(); w.writerows(videos)
                self.say(f"Wrote {len(videos)} videos to {yout}"); self.light(5, "ok")
            else:
                self.light(5, "skip")

            # 7 news sites (WordPress search API; see news_scan.py)
            if cfg.get("news") and not self.stop.is_set():
                self.light(6, "run")
                try:
                    sys.path.insert(0, HERE); import news_scan
                    sites = None
                    if cfg.get("news_sites") and os.path.exists(cfg["news_sites"]):
                        sites = news_scan.SITES + [tuple((l.strip().split(",") + ["", ""])[:3]) for l in open(cfg["news_sites"]) if l.strip() and not l.startswith("#")]
                    nout = os.path.join(os.path.dirname(cfg["out"] or os.path.join(HERE, "x")), "news")
                    rows = news_scan.scan(nout, sites=sites, log=self.say, stop=self.stop.is_set)
                    self.say(f"News: {len(rows)} addresses written to {nout}"); self.light(6, "ok")
                except Exception as e:
                    self.say(f"News scan stopped: {e}"); self.light(6, "fail")
            else:
                self.light(6, "skip")

            # 8 search sweep (search_sweep.py)
            if cfg.get("sweep") and not self.stop.is_set():
                self.light(7, "run")
                try:
                    sys.path.insert(0, HERE); import search_sweep
                    b = (cfg.get("sweep_backend") or "ddgs").strip()
                    sts = [x.strip().upper() for x in (cfg.get("sweep_states") or "").split(",") if x.strip()] or None
                    try: lim = int(cfg.get("sweep_limit") or 500)
                    except ValueError: lim = 500
                    sout = os.path.join(os.path.dirname(cfg["out"] or os.path.join(HERE, "x")), "search")
                    rows = search_sweep.run(sout, backend="searxng" if b.startswith("http") else "ddgs", searxng=b, states=sts, limit=lim,
                                            log=self.say, stop=self.stop.is_set)
                    self.say(f"Search sweep: {len(rows)} addresses so far in {sout}"); self.light(7, "ok")
                except Exception as e:
                    self.say(f"Search sweep stopped: {e}"); self.light(7, "fail")
            else:
                self.light(7, "skip")

            # 9 link crawl (link_crawl.py)
            if cfg.get("crawl") and not self.stop.is_set():
                self.light(8, "run")
                try:
                    sys.path.insert(0, HERE); import link_crawl
                    try: pg = int(cfg.get("crawl_pages") or 3000)
                    except ValueError: pg = 3000
                    cout = os.path.join(os.path.dirname(cfg["out"] or os.path.join(HERE, "x")), "crawl")
                    hits = link_crawl.run(cout, pages=pg, log=self.say, stop=self.stop.is_set)
                    self.say(f"Link crawl: {len(hits)} located places so far in {cout} (see collections.csv for the best sites)"); self.light(8, "ok")
                except Exception as e:
                    self.say(f"Link crawl stopped: {e}"); self.light(8, "fail")
            else:
                self.light(8, "skip")

            # 10 website checks (site_check.py) and 11 documents (fetch_docs.py)
            base_out = os.path.dirname(cfg["out"] or os.path.join(HERE, "x"))
            for idx, key, modname, sub in ((9, "sites", "site_check", "sitecheck"), (10, "docs", "fetch_docs", ""), (11, "lists", "read_lists", ""), (12, "hist", "history_links", ""), (13, "cine", "cinema_treasures", "theaters")):
                if cfg.get(key) and not self.stop.is_set():
                    self.light(idx, "run")
                    try:
                        sys.path.insert(0, HERE); mod = __import__(modname)
                        if key == "lists":
                            try: import docling  # noqa: F401
                            except ImportError:
                                self.say("Town lists: installing Docling for scanned pages (one time, about 1 GB; free, MIT licence)")
                                subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "docling"], check=False)
                        kw = {"most": int(cfg.get("hist_max") or 3000)} if key == "hist" else {}
                        mod.run(os.path.join(base_out, sub) if sub else base_out, log=self.say, stop=self.stop.is_set, **kw); self.light(idx, "ok")
                    except Exception as e:
                        self.say(f"{STEPS[idx]} stopped: {e}"); self.light(idx, "fail")
                else:
                    self.light(idx, "skip")

            # 14 write
            self.light(14, "run")
            out = cfg["out"] or os.path.join(HERE, "urbex_posts.csv")
            with open(out, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader()
                for p in sorted(posts.values(), key=lambda x: x["created"] or "", reverse=True): w.writerow(p)
            self.light(14, "ok"); self.q.put(("count", len(posts)))
            self.say(f"Wrote {len(posts)} posts to {out}")
            self.q.put(("done", f"Done: {len(posts)} posts saved to\n{out}\n\nSend that CSV, youtube_videos.csv, the reddit, news, search, crawl, theaters and by_hand folders (whichever were made) to Claude for geocoding and demolition checks."))
        except Exception as e:
            self.q.put(("error", f"Stopped with an error:\n{e}"))


if __name__ == "__main__":
    root = tk.Tk()
    try: ttk.Style().theme_use("vista")
    except Exception: pass
    App(root)
    root.mainloop()
