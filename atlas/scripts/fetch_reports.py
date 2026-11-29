#!/usr/bin/env python3
"""Correction reports sent from the map, approved by the repository owner.

  python scripts/fetch_reports.py fetch            -> raw/reports.json (approved GitHub issues with the "approved" label)
  python scripts/fetch_reports.py apply <sites.json> -> updates matching places in that file

A report only ever changes a place's condition and adds a "Reported" line linking the issue. Nothing is deleted:
"in use" and "reused" set the condition to Active, "demolished" to Demolished, "still abandoned" to Standing,
abandoned (only where the place had no researched condition). "Wrong location or name" only adds the note.
Reports are read from the public issues API, so no key is needed (60 requests an hour is plenty).
"""
import json, os, re, sys, time, urllib.request

REPO = os.environ.get("REPORTS_REPO", "myceliation/vap")
OUT = "raw/reports.json"
STATUS = [("not abandoned", "inuse"), ("in use", "inuse"), ("rebuilt", "reused"), ("reused", "reused"),
          ("demolished", "demolished"), ("gone", "demolished"), ("still abandoned", "abandoned"),
          ("wrong location", "wrongloc"), ("wrong name", "wrongloc")]
COND = {"inuse": "Active: operating, reopened or reused", "reused": "Active: operating, reopened or reused",
        "demolished": "Demolished", "abandoned": "Standing, abandoned"}


def kind(text):
    t = (text or "").lower()
    for k, v in STATUS:
        if k in t:
            return v
    return "other"


def field(body, label):
    m = re.search(r"### " + re.escape(label) + r"\s+([\s\S]*?)(?=\n### |$)", body or "")
    v = m.group(1).strip() if m else ""
    return "" if v == "_No response_" else v


def fetch():
    out, page = [], 1
    while True:
        url = f"https://api.github.com/repos/{REPO}/issues?labels=approved&state=all&per_page=100&page={page}"
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "decay-atlas"})
        tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if tok:
            req.add_header("Authorization", "Bearer " + tok)
        try:
            items = json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:  # keep the last list rather than stop the rebuild
            print(f"reports: could not read issues ({e}); keeping {OUT} as it is"); return
        for it in items:
            b = it.get("body") or ""
            date = (it.get("closed_at") or it["created_at"])[:10]
            ids = [x for x in re.split(r"[,\s]+", field(b, "Place ID")) if x]
            ev = field(b, "Details and how you know")
            st = field(b, "What you found")
            if len(ids) == 1:
                out.append({"id": ids[0], "kind": kind(st), "status": st, "text": ev[:400], "date": date, "issue": it["number"]})
            else:  # a batch from "Send unsent notes": one line per place in the details
                for line in ev.splitlines():
                    p = [x.strip() for x in line.lstrip("- ").split("|")]
                    if len(p) >= 4 and p[0]:
                        out.append({"id": p[0], "kind": kind(p[3]), "status": p[3], "text": (p[5] if len(p) > 5 else "")[:400],
                                    "date": p[4] if len(p) > 4 and re.match(r"\d{4}-\d\d-\d\d", p[4]) else date, "issue": it["number"]})
        if len(items) < 100:
            break
        page += 1; time.sleep(1)
    os.makedirs("raw", exist_ok=True)
    json.dump(out, open(OUT, "w"), indent=1)
    print(f"reports: {len(out)} approved place reports")


def apply(path):
    if not os.path.exists(OUT):
        print("reports: none fetched"); return
    reps = {}
    for r in json.load(open(OUT)):
        if r["date"] >= reps.get(r["id"], {}).get("date", ""):
            reps[r["id"]] = r  # the newest approved report for a place wins
    d = json.load(open(path)); m = d.get("meta", d); S = d["sites"]; cond = m["cond"]; n = 0
    for s in S:
        r = reps.get(s.get("i"))
        if not r:
            continue
        cd = COND.get(r["kind"])
        if cd and cd in cond and not (r["kind"] == "abandoned" and s.get("cd", 0) not in (0, 6)):
            s["cd"] = cond.index(cd)
        s.setdefault("x", {})["Reported"] = f"{r['status'] or r['kind']}, {r['date']}" + (f": {r['text']}" if r["text"] else "") + \
            f" (correction #{r['issue']}, github.com/{REPO}/issues/{r['issue']})"
        n += 1
    json.dump(d, open(path, "w"), separators=(",", ":"), ensure_ascii=False)
    print(f"reports: applied to {n} places in {path}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["fetch"]:
        fetch()
    elif sys.argv[1:2] == ["apply"]:
        for p in sys.argv[2:]:
            apply(p)
    else:
        print(__doc__)
