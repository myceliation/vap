"""Write files.json in a map data folder: every file the published site reads, with its size. The site's
"Save for offline" button and the offline builds (Windows zip, Android app) use it to know what to download.
Usage: python files_index.py <data folder> [<data folder> ...]"""
import json, os, sys
SKIP_TOP = {"sites.json", "base.json", "lines.json", "core.json", "pts.json", "pts.bin", "files.json", "st_half", "regions", "regions.json"}
for root in sys.argv[1:]:
    out = []
    for dp, dn, fn in os.walk(root):
        rel = os.path.relpath(dp, root)
        if rel != "." and rel.split(os.sep)[0] in SKIP_TOP: continue
        for f in fn:
            if rel == "." and f in SKIP_TOP: continue
            if f.startswith(".") or f.endswith(".md") or f.endswith(".yml"): continue
            p = f if rel == "." else os.path.join(rel, f).replace(os.sep, "/")
            out.append([p, os.path.getsize(os.path.join(dp, f))])
    out.sort()
    json.dump({"files": out, "bytes": sum(s for _, s in out)}, open(os.path.join(root, "files.json"), "w"), separators=(",", ":"))
    print(root, len(out), "files,", round(sum(s for _, s in out) / 1e6, 1), "MB")
