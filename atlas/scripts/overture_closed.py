"""Overture Maps places in the map region whose operating_status is not 'open' (permanently/temporarily closed)."""
import duckdb, pickle, sys
REL = sys.argv[1] if len(sys.argv) > 1 else "2026-11-18.0"
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
con.execute(f"""COPY (SELECT id, names.primary AS name, basic_category AS cat, taxonomy.primary AS tax, operating_status, confidence,
  bbox.xmin AS lon, bbox.ymin AS lat, addresses[1].freeform AS addr, addresses[1].locality AS town,
  list_transform(sources, lambda s: s.dataset) AS srcs, list_transform(sources, lambda s: s.update_time) AS upd
  FROM read_parquet('s3://overturemaps-us-west-2/release/{REL}/theme=places/type=place/*', hive_partitioning=1)
  WHERE bbox.xmin BETWEEN {x0} AND {x1} AND bbox.ymin BETWEEN {y0} AND {y1} AND operating_status IS NOT NULL AND operating_status <> 'open')
  TO 'raw/overture/closed.parquet' (FORMAT parquet)""")
print(con.execute("SELECT operating_status, count(*) FROM 'raw/overture/closed.parquet' GROUP BY 1").fetchall())
print(con.execute("SELECT name, cat, town, srcs, confidence FROM 'raw/overture/closed.parquet' USING SAMPLE 10").fetchall())
