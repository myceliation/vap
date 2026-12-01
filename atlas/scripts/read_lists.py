#!/usr/bin/env python3
"""Reads the town replies in data/raw/vap_mail_2026 (PDF, scanned PDF, image, Excel, CSV, Word, e-mail, zip),
pulls out each property (address, block and lot), labels the kind of list, finds coordinates with the free
US Census geocoder, and adds the rows to data/properties.csv (round 2026). Runs on this PC; no Claude needed.

  python read_lists.py              (also a step in the harvest app: "Town lists")

Text recognition for scans uses Docling (IBM, MIT licence; tables and OCR in one tool) when it is installed
(pip install docling), else OCRmyPDF or Tesseract if present. Files it cannot read are listed in
data/raw/vap_mail_2026/unread.txt so they can be checked by hand.
Kind of list, from the file name: "(violations)" code violation, "(unsafe structures)" unsafe structure,
"(foreclosure ...)" foreclosure registry, "(water disconnected)" water shut-off; anything else is the town's
vacant and abandoned property list. Owner names are never kept, only the address, block and lot.
"""
import csv, email, io, json, os, re, shutil, subprocess, sys, time, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
MAIL = os.path.join(ROOT, "data", "raw", "vap_mail_2026"); PROPS = os.path.join(ROOT, "data", "properties.csv")
SUF = r"(?:st|street|ave|avenue|rd|road|dr|drive|ln|lane|blvd|boulevard|ct|court|pl|place|way|ter|terrace|pike|tpke|turnpike|hwy|highway|route|rt|cir|circle|pkwy|parkway|sq|square|row|trl|trail|aly|alley|xing|crossing)"
ADDR = re.compile(rf"\b(\d{{1,5}}[A-Z]?(?:-\d{{1,5}})?\s+(?:[NSEW]\.?\s+)?(?:[A-Za-z0-9'.]+\s+){{0,4}}{SUF})\b\.?", re.I)
BL = re.compile(r"\bB(?:lock|LK|lk)?\.?\s*:?\s*(\d+(?:\.\d+)?)\s*[,/ ]+\s*L(?:ot|OT|t)?\.?\s*:?\s*(\d+(?:\.\d+)?)(?:\s*[,/ ]+\s*(?:Q(?:ual)?\.?\s*:?\s*)?(C\d+[A-Z0-9.]*))?", re.I)
def kind_of(fn):
    f = fn.lower()
    if "violation" in f: return "Code violation"
    if "unsafe" in f or "item 2" in f: return "Unsafe structure"
    if "foreclos" in f: return "Foreclosure registry"
    if "water" in f: return "Water shut-off"
    if "dca" in f: return "State code notice or order"
    return "Vacant and abandoned property list"
def town_of(fn): return re.sub(r"\s*\(.*?\)", "", os.path.splitext(fn)[0]).strip()

def ocr_pdf(path, log):
    try:
        from docling.document_converter import DocumentConverter
        t = DocumentConverter().convert(path).document.export_to_markdown()
        open(path + ".ocr.txt", "w", encoding="utf-8").write(t); return t
    except ImportError: pass
    except Exception as e: log(f"  Docling could not read {os.path.basename(path)}: {e}")
    if shutil.which("ocrmypdf"):
        out = path + ".ocr.pdf"
        subprocess.run(["ocrmypdf", "--skip-text", "-q", path, out], check=False)
        if os.path.exists(out):
            import pdfplumber
            with pdfplumber.open(out) as p: return "\n".join(pg.extract_text() or "" for pg in p.pages)
    return None

def clean_addr(a):
    a = re.sub(r"^(?:\d+\s+)+(?=\d+[A-Z]?\s+[A-Za-z])", "", a.strip())   # OCR column bleed: "8473 331 QUAIL ROAD" -> "331 QUAIL ROAD"
    return re.sub(r"\s+", " ", a)
def text_rows(text):
    rows = []
    for line in text.splitlines():
        a = ADDR.search(line); b = BL.search(line)
        if a or b: rows.append({"address": clean_addr(a.group(1)) if a else "", "block": b.group(1) if b else "", "lot": b.group(2) if b else "", "qualifier": (b.group(3) or "") if b else ""})
    return rows

def table_rows(rows):
    """rows: list of lists. Finds the header row, then reads block, lot, qualifier and address columns."""
    out = []; hdr = None; ix = {}
    for r in rows:
        cells = [str(c).strip() if c is not None else "" for c in r]
        low = [c.lower() for c in cells]
        if hdr is None and any(re.search(r"\b(block|address|location|property)\b", c) for c in low):
            hdr = low
            for i, c in enumerate(low):
                if "block" in c and "block" not in ix: ix["block"] = i
                elif re.search(r"\blot\b", c) and "lot" not in ix: ix["lot"] = i
                elif re.search(r"qual", c) and "qualifier" not in ix: ix["qualifier"] = i
                elif re.search(r"^(house|street|st)?\s*(no\.?|number|#)$", c) and "num" not in ix: ix["num"] = i
                elif re.search(r"address|location|property|street", c) and "address" not in ix and "owner" not in c and "mail" not in c and "descr" not in c: ix["address"] = i
            continue
        if hdr is None:
            out += text_rows(" | ".join(cells)); continue
        g = lambda k: cells[ix[k]] if k in ix and ix[k] < len(cells) else ""
        addr = g("address"); blk = g("block"); lot = g("lot")
        if g("num") and addr and not re.match(r"^\d", addr): addr = re.sub(r"\.0$", "", g("num")) + " " + addr
        if "address" not in ix:
            m = ADDR.search(" ".join(cells)); addr = m.group(1) if m else ""
        addr = re.sub(r"^0+\s+", "", re.sub(r"\s+", " ", addr)).strip()
        if addr and not re.match(r"^\d", addr) and not (blk and lot and len(addr) < 40): addr = ""        # descriptions and notes are not addresses
        if blk.upper() in ("N/A", "NA", "-"): blk = lot = ""
        if addr or (blk and lot): out.append({"address": re.sub(r"\s+", " ", addr), "block": re.sub(r"\.0$", "", blk), "lot": re.sub(r"\.0$", "", lot), "qualifier": g("qualifier")})
    return out

def read(path, log):
    ext = os.path.splitext(path)[1].lower(); name = os.path.basename(path)
    if os.path.exists(path + ".ocr.txt"):                 # text already recognised (by this script, Docling, or the OCR pass)
        return text_rows(open(path + ".ocr.txt", encoding="utf-8", errors="replace").read())
    try:
        if ext in (".xlsx", ".xlsm"):
            import openpyxl; wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            return sum((table_rows(list(ws.iter_rows(values_only=True))) for ws in wb.worksheets), [])
        if ext == ".xls":
            import xlrd; wb = xlrd.open_workbook(path)
            return sum((table_rows([sh.row_values(i) for i in range(sh.nrows)]) for sh in wb.sheets()), [])
        if ext == ".csv":
            return table_rows(list(csv.reader(open(path, encoding="utf-8-sig", errors="replace"))))
        if ext == ".docx":
            import docx; d = docx.Document(path); out = []
            for t in d.tables: out += table_rows([[c.text for c in r.cells] for r in t.rows])
            return out + text_rows("\n".join(p.text for p in d.paragraphs))
        if ext == ".doc":
            for tool in ("antiword", "catdoc"):
                if shutil.which(tool): return text_rows(subprocess.run([tool, path], capture_output=True, text=True).stdout)
            return None
        if ext == ".eml":
            m = email.message_from_bytes(open(path, "rb").read()); txt = ""
            for part in m.walk():
                if part.get_content_type() == "text/plain": txt += part.get_payload(decode=True).decode("utf-8", "replace")
            return text_rows(txt)
        if ext == ".zip":
            out = []; z = zipfile.ZipFile(path); tmp = path + "_unzipped"; z.extractall(tmp)
            for root, _, fs in os.walk(tmp):
                for f in fs: out += read(os.path.join(root, f), log) or []
            return out
        if ext == ".pdf":
            import pdfplumber; txt = ""; tabs = []
            with pdfplumber.open(path) as p:
                for pg in p.pages:
                    txt += (pg.extract_text() or "") + "\n"
                    for t in pg.extract_tables() or []: tabs.append(t)
            if len(txt.split()) < 25 * max(1, txt.count("\f") + 1):
                o = ocr_pdf(path, log)
                if o is None: return None
                return text_rows(o)
            rows = sum((table_rows(t) for t in tabs), []) if tabs else []
            return rows or text_rows(txt)
        if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            o = ocr_pdf(path, log); return text_rows(o) if o else None
    except Exception as e:
        log(f"  {name}: {e}"); return None
    return None

def geocode(rows, log, save=lambda: None, budget=1e9):
    t0 = time.time()
    todo = [r for r in rows if r["address"] and not r.get("lat")]
    for i in range(0, len(todo), 500):
        if time.time() - t0 > budget: log("  geocoding paused; run again to continue"); return
        buf = io.StringIO(); w = csv.writer(buf)
        for j, r in enumerate(todo[i:i + 500]): r.setdefault("tried", 1); w.writerow([j, r["address"], r["municipality"], "NJ", ""])
        body = ("--x\r\nContent-Disposition: form-data; name=\"benchmark\"\r\n\r\nPublic_AR_Current\r\n--x\r\nContent-Disposition: form-data; name=\"addressFile\"; filename=\"a.csv\"\r\n"
                "Content-Type: text/csv\r\n\r\n" + buf.getvalue() + "\r\n--x--\r\n").encode()
        try:
            req = urllib.request.Request("https://geocoding.geo.census.gov/geocoder/locations/addressbatch", data=body, headers={"Content-Type": "multipart/form-data; boundary=x"})
            res = urllib.request.urlopen(req, timeout=600).read().decode("utf-8", "replace")
        except Exception as e:
            log(f"  geocoder not reachable: {e}"); return
        for rec in csv.reader(io.StringIO(res)):
            if len(rec) >= 6 and rec[2] == "Match":
                lon, lat = rec[5].split(","); r = todo[i + int(rec[0])]; r["lat"], r["lon"] = round(float(lat), 6), round(float(lon), 6); r["geocode_method"] = "census " + rec[3].lower()
        for r in todo[i:i + 500]:
            if not r.get("lat"): r["geocode_method"] = "census no match"
        save(); log(f"  geocoded {min(i + 500, len(todo))}/{len(todo)}")

def run(outdir=None, log=print, stop=lambda: False):
    old = list(csv.DictReader(open(PROPS, encoding="utf-8"))); cols = list(old[0].keys())
    if "list_type" not in cols: cols.append("list_type")
    county = {r["municipality"]: r["county"] for r in old if r.get("county")}
    NJM = json.load(open(os.path.join(HERE, "nj_munis.json"))) if os.path.exists(os.path.join(HERE, "nj_munis.json")) else {}
    def muni(town, fn):            # NJ municipal code and county; "(Warren)" or "(Morris)" in a file name picks between towns of the same name
        hint = re.search(r"\((\w[\w ]+?)\)", fn)
        c = [v for k, v in NJM.items() if k.lower() in (town.lower(), re.sub(r" (City|Town)$", "", town).lower())]
        if hint and len(c) > 1: c = [v for v in c if v[1].lower() == hint.group(1).lower()] or c
        return c[0] if len(c) == 1 else ("", county.get(town, ""))
    seen = {(r["municipality"].lower(), r["address"].lower(), r["block"], r["lot"], r.get("list_type", "")) for r in old if r.get("round") == "2026"}
    new, unread = [], []
    for fn in sorted(os.listdir(MAIL)):
        if stop(): break
        p = os.path.join(MAIL, fn)
        if not os.path.isfile(p) or fn.endswith((".json", ".txt", ".ocr.pdf")): continue
        rows = read(p, log)
        if rows is None: unread.append(fn); log(f"Town lists: could not read {fn} (needs OCR or a hand check)"); continue
        town, kind = town_of(fn), kind_of(fn); n = 0
        for r in rows:
            mc, cty = muni(town, fn)
            r.update(municipality=town, muni_code=mc, county=cty, source_file=fn, list_date="2026", round="2026", listed_status=kind, list_type=kind, geocode_method="unresolved")
            key = (town.lower(), r["address"].lower(), r["block"], r["lot"], kind)
            if key in seen: continue
            seen.add(key); new.append(r); n += 1
        log(f"Town lists: {fn}: {n} properties ({kind.lower()})")
    open(os.path.join(MAIL, "unread.txt"), "w").write("\n".join(unread))
    if DRY:
        json.dump(new, open(os.path.join(MAIL, "parsed_preview.json"), "w"), indent=0); log(f"dry run: {len(new)} rows in parsed_preview.json"); return len(new)
    allrows = old + new
    def save():
        with open(PROPS + ".tmp", "w", newline="", encoding="utf-8") as f:     # older rows keep their values; the list_type column is added
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(allrows)
        os.replace(PROPS + ".tmp", PROPS)
    save()
    geocode([r for r in allrows if r.get("round") == "2026" and not r.get("lat") and r.get("geocode_method") != "census no match"], log, save, BUDGET)
    open(os.path.join(MAIL, "unread.txt"), "w").write("\n".join(unread))
    log(f"Town lists: {len(new)} properties added to data/properties.csv; {sum(1 for r in new if r.get('lat'))} placed on the map; {len(unread)} files need OCR or a hand check (unread.txt)")
    return len(new)

DRY = "--dry" in sys.argv
BUDGET = float(sys.argv[sys.argv.index("--budget") + 1]) if "--budget" in sys.argv else 1e9
if __name__ == "__main__": run()
