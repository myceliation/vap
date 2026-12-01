"""Overture building outlines near every mapped place (core and regions): bounding boxes only, for the
"is there still a building here" test in reuse_check.py.  -> raw/overture/near_buildings.parquet"""
import duckdb, json, glob, sys
REL = sys.argv[1] if len(sys.argv) > 1 else "2026-11-18.0"
pts = []
for p in ["site/data/sites.json"] + glob.glob("ne/*/site/data/sites.json"):
    pts += [(s["o"], s["a"]) for s in json.load(open(p))["sites"]]
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
con.execute("CREATE TABLE cells AS SELECT DISTINCT CAST(floor(o*500) AS INT)+dx AS cx, CAST(floor(a*500) AS INT)+dy AS cy FROM (SELECT unnest(?) AS o, unnest(?) AS a), range(-1,2) t1(dx), range(-1,2) t2(dy)",
            [[p[0] for p in pts], [p[1] for p in pts]])
x0, x1 = min(p[0] for p in pts) - .01, max(p[0] for p in pts) + .01; y0, y1 = min(p[1] for p in pts) - .01, max(p[1] for p in pts) + .01
print("cells", con.execute("select count(*) from cells").fetchone(), flush=True)
con.execute(f"""COPY (SELECT b.bbox.xmin x0, b.bbox.ymin y0, b.bbox.xmax x1, b.bbox.ymax y1
  FROM read_parquet('s3://overturemaps-us-west-2/release/{REL}/theme=buildings/type=building/*', hive_partitioning=1) b
  SEMI JOIN cells c ON c.cx = CAST(floor((b.bbox.xmin+b.bbox.xmax)/2*500) AS INT) AND c.cy = CAST(floor((b.bbox.ymin+b.bbox.ymax)/2*500) AS INT)
  WHERE b.bbox.xmin BETWEEN {x0} AND {x1} AND b.bbox.ymin BETWEEN {y0} AND {y1})
  TO 'raw/overture/near_buildings.parquet' (FORMAT parquet)""")
print(con.execute("SELECT count(*) FROM 'raw/overture/near_buildings.parquet'").fetchall())
