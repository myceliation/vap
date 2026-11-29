#!/usr/bin/env python3
"""Closed businesses from Foursquare's open places data (FSQ OS Places, Apache 2.0), for the whole map area.

Foursquare publishes about 100 million places with a date_closed field: places its users and partners reported as
permanently closed. It is the nearest free equivalent to the "Permanently closed" labels on Google Maps (which may
not be harvested). Overture's operating_status is already used; this adds the places only Foursquare knows.

Needs a free Hugging Face account: sign in at huggingface.co, open
https://huggingface.co/datasets/foursquare/fsq-os-places and accept the terms (approved at once), then make a read
token (Settings, Access Tokens) and put it in Documents\\Claude\\api-keys.json as HF_TOKEN.

  python atlas/scripts/fetch_fsq_closed.py        -> raw/fsq/closed.parquet (same columns as raw/overture/closed.parquet)
add_layers.py (core) and ne_regions.py (Northeast) read it beside the Overture file; places already on the map are
matched by name and distance and not added twice. Only rows with date_closed set are kept.
"""
import os, sys, json, urllib.request

S0, W0, N0, E0 = 37.8, -80.6, 52.0, -59.5
REG = ["NJ", "NY", "PA", "DE", "MD", "DC", "CT", "RI", "MA", "VT", "NH", "ME", "QC", "NB", "NS", "PE", "NL", "VA", "WV", "OH", "ON"]


def token():
    try:
        import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from keys import key
        t = key("HF_TOKEN")
    except ImportError: t = ""
    t = t or os.environ.get("HF_TOKEN")
    for p in ("data/raw/_keys/hf_token.txt", "../data/raw/_keys/hf_token.txt", "../../data/raw/_keys/hf_token.txt"):
        if not t and os.path.exists(p):
            t = open(p).read().strip()
    return t


def latest(tok):
    req = urllib.request.Request("https://huggingface.co/api/datasets/foursquare/fsq-os-places", headers={"Authorization": "Bearer " + tok})
    files = [s["rfilename"] for s in json.load(urllib.request.urlopen(req, timeout=60))["siblings"]]
    dts = sorted({f.split("/")[1] for f in files if f.startswith("release/dt=") and "/places/" in f})
    return dts[-1]


def main():
    tok = token()
    if not tok:
        print("fsq: no Hugging Face token (see the top of this file); skipped"); return
    import duckdb
    dt = latest(tok); print("fsq: release", dt, flush=True)
    c = duckdb.connect()
    c.execute("INSTALL httpfs; LOAD httpfs;")
    c.execute(f"CREATE SECRET hf (TYPE huggingface, TOKEN '{tok}')")
    os.makedirs("raw/fsq", exist_ok=True)
    src = f"hf://datasets/foursquare/fsq-os-places/release/{dt}/places/parquet/*.parquet"
    regs = ",".join(f"'{r}'" for r in REG)
    c.execute(f"""COPY (
      SELECT 'fsq' || fsq_place_id AS id, name,
             lower(regexp_replace(coalesce(list_extract(string_split(fsq_category_labels[1], ' > '), -1), ''), '[^A-Za-z0-9]+', '_', 'g')) AS cat,
             'permanently_closed' AS operating_status, 0.8 AS confidence, longitude AS lon, latitude AS lat,
             address AS addr, locality AS town, region, ['Foursquare'] AS srcs, [CAST(date_closed AS VARCHAR)] AS upd
      FROM read_parquet('{src}')
      WHERE date_closed IS NOT NULL AND latitude BETWEEN {S0} AND {N0} AND longitude BETWEEN {W0} AND {E0}
        AND country IN ('US','CA') AND (region IN ({regs}) OR region IS NULL) AND name IS NOT NULL
    ) TO 'raw/fsq/closed.parquet' (FORMAT parquet)""")
    n = c.execute("SELECT count(*) FROM 'raw/fsq/closed.parquet'").fetchone()[0]
    print(f"fsq: {n} closed places saved to raw/fsq/closed.parquet")


if __name__ == "__main__":
    main()
