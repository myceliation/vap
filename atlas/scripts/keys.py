"""API keys for the Decay Atlas tools.

All of the owner's keys live in one shared, private file: %USERPROFILE%\\Documents\\Claude\\api-keys.json
(never committed or uploaded). key("DPLA_KEY") looks there first, then in an environment variable of the same
name, then in data/raw/_keys/<name>.txt for older setups. Returns "" when a key is missing, so callers can skip.
"""
import json, os
SHARED = [os.path.expanduser(r"~\Documents\Claude\api-keys.json"), os.path.expanduser("~/Documents/Claude/api-keys.json"),
          os.path.expanduser("~/mnt/Claude/api-keys.json")]
HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(HERE, "..", "..", "data", "raw", "_keys")

def key(name):
    for p in SHARED:
        if os.path.exists(p):
            try:
                v = json.load(open(p, encoding="utf-8")).get(name, "")
                if v: return v.strip()
            except Exception: pass
    if os.environ.get(name): return os.environ[name].strip()
    for f in (name.lower() + ".txt", name.lower().replace("_key", "").replace("_token", "") + "_key.txt", "hf_token.txt" if name == "HF_TOKEN" else ""):
        p = os.path.join(OLD, f)
        if f and os.path.exists(p): return open(p, encoding="utf-8").read().strip()
    return ""
