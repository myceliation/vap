#!/usr/bin/env python3
"""Downloads documents listed in docs_wanted.txt (one "folder | url | note" per line) into the harvest output folder.

Used for reports that a site serves to a person in a browser but not always to a script, such as the 1984 Walpack
survey on DTIC. A download counts only if the file really is a PDF (or the type the address names); an HTML page
in its place (a maintenance notice or a "please verify" page) is set aside and tried again next run. No login,
CAPTCHA or other check is ever bypassed: if a site keeps refusing, save the file by hand into the same folder.
"""
import os, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) decay-atlas-docs/1.0"}

def run(outdir, log=print, stop=lambda: False):
    got = 0
    for line in open(os.path.join(HERE, "docs_wanted.txt"), encoding="utf-8"):
        if stop(): break
        line = line.strip()
        if not line or line.startswith("#"): continue
        folder, url, note = (x.strip() for x in (line.split("|") + ["", ""])[:3])
        d = os.path.join(outdir, folder); os.makedirs(d, exist_ok=True)
        name = url.rstrip("/").rsplit("/", 1)[-1] or "document"
        path = os.path.join(d, name)
        if os.path.exists(path) and os.path.getsize(path) > 10000: log(f"Documents: already have {folder}/{name}"); continue
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()
        except Exception as e:
            log(f"Documents: {name} not available now ({e}); will try again next run"); continue
        want_pdf = name.lower().endswith(".pdf")
        if want_pdf and not data.startswith(b"%PDF"):
            log(f"Documents: {name} came back as a web page, not a PDF (site down or asking for a person); will try again next run"); continue
        open(path, "wb").write(data); got += 1
        log(f"Documents: saved {folder}/{name} ({len(data)//1024} KB) {note}")
        time.sleep(3)
    return got
