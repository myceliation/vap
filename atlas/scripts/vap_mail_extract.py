#!/usr/bin/env python3
"""Pull the OPRA response attachments (vacant and abandoned property lists) out of a Gmail export, file them by
county and town, and list which towns' lists are still missing from data/properties.csv.

Why: 193 towns answered the 2025-26 OPRA requests with a list attached, but only 30 towns' lists were saved and
parsed. The rest are still attachments in Gmail.

1. Export the mail once with Google Takeout (takeout.google.com): deselect all, tick Mail, "All Mail data included"
   -> choose only the label or folder the OPRA replies are in (or all mail), format MBOX. Download and unzip it.
2. Run, from the vap folder:
       python atlas/scripts/vap_mail_extract.py "path/to/All mail Including Spam and Trash.mbox"
3. Attachments are saved as data/raw/<County>/<Town>/<date>_<file name>, with data/raw/_mail_manifest.csv listing
   every one (town, county, date, sender's domain, subject, file, new or already saved). Then ask Claude to parse
   the new lists into data/properties.csv and rebuild the VAP records on the map.

Only messages whose subject or text mentions OPRA, a records request, or vacant or abandoned property are read,
and only spreadsheet, PDF, Word, CSV and image attachments are saved. Nothing is sent anywhere.
"""
import csv, email, email.policy, hashlib, mailbox, os, re, sys
from email.utils import parsedate_to_datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DATA = os.path.join(ROOT, "data")
KEEP = re.compile(r"\.(xlsx|xls|xlsm|csv|pdf|docx|doc|txt|rtf|tif|tiff|jpg|jpeg|png)$", re.I)
TOPIC = re.compile(r"\bOPRA\b|open public records|records request|vacant|abandoned|VAP\b", re.I)
norm = lambda t: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (t or "").lower())).strip()


def towns():
    T = {}
    p = os.path.join(DATA, "requests.csv")
    for r in csv.DictReader(open(p, encoding="utf-8")):
        T[norm(r["municipality"])] = (r["county"], r["municipality"])
    return T


def match_town(T, *texts):
    for t in texts:
        n = norm(t)
        best = None
        for k, v in T.items():
            if k and re.search(r"\b" + re.escape(k) + r"\b", n) and (best is None or len(k) > len(best[0])):
                best = (k, v)
        if best: return best[1]
        # "Chester Township" written without the type word, or "Twp."
        for k, v in T.items():
            base = re.sub(r"\b(township|borough|city|town|village)\b", "", k).strip()
            if len(base) > 3 and re.search(r"\b" + re.escape(base) + r"\b", n): return v
    return None


def main(paths):
    T = towns(); have = set()
    pp = os.path.join(DATA, "properties.csv")
    if os.path.exists(pp):
        have = {r["municipality"] for r in csv.DictReader(open(pp, encoding="utf-8"))}
    man_p = os.path.join(DATA, "raw", "_mail_manifest.csv"); rows = []; seen = set(); n_new = 0
    for path in paths:
        for msg in mailbox.mbox(path, factory=lambda f: email.message_from_binary_file(f, policy=email.policy.default)):
            subj = str(msg.get("subject") or ""); frm = str(msg.get("from") or "")
            try: body = (msg.get_body(preferencelist=("plain", "html")) or msg).get_content()[:20000]
            except Exception: body = ""
            if not TOPIC.search(subj + " " + body[:4000]): continue
            atts = [p for p in msg.iter_attachments() if KEEP.search(p.get_filename() or "")]
            if not atts: continue
            tw = match_town(T, subj.split("–")[-1], subj, body[:3000]) or ("_unmatched", re.sub(r".*@", "", frm).strip("> ").replace(".", "_")[:40])
            try: dt = parsedate_to_datetime(msg["date"]).strftime("%Y-%m-%d")
            except Exception: dt = "undated"
            for a in atts:
                data = a.get_payload(decode=True) or b""
                h = hashlib.sha1(data).hexdigest()
                if h in seen: continue
                seen.add(h)
                fn = re.sub(r'[\\/:*?"<>|]+', "_", a.get_filename())[:120]
                d = os.path.join(DATA, "raw", tw[0].replace(" ", "_"), tw[1].replace(" ", "_")); os.makedirs(d, exist_ok=True)
                out = os.path.join(d, f"{dt}_{fn}")
                new = not os.path.exists(out)
                if new: open(out, "wb").write(data); n_new += 1
                rows.append({"county": tw[0], "municipality": tw[1], "date": dt, "from_domain": re.sub(r".*@", "", frm).strip("> "),
                             "subject": subj[:200], "file": os.path.relpath(out, ROOT), "bytes": len(data), "new": new,
                             "town_already_parsed": tw[1] in have})
    with open(man_p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["file"]); w.writeheader(); w.writerows(rows)
    towns_new = {r["municipality"] for r in rows if not r["town_already_parsed"]}
    print(f"{len(rows)} attachments ({n_new} new) from {len({r['municipality'] for r in rows})} towns; "
          f"{len(towns_new)} towns not yet in properties.csv. List: {man_p}")


if __name__ == "__main__":
    if len(sys.argv) < 2: print(__doc__); sys.exit(1)
    main(sys.argv[1:])
