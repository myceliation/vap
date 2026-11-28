"""Overture Maps places marked closed, for the whole Northeast (Maryland to Maine, Quebec and the Maritimes).
Writes ne/raw/closed.parquet. The core region is filtered out later by county."""
import duckdb, sys
REL = sys.argv[1] if len(sys.argv) > 1 else "2026-11-18.0"
x0, y0, x1, y1 = -80.6, 37.85, -59.6, 49.6
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
con.execute(f"""COPY (SELECT id, names.primary AS name, basic_category AS cat, operating_status, confidence,
  bbox.xmin AS lon, bbox.ymin AS lat, addresses[1].freeform AS addr, addresses[1].locality AS town, addresses[1].region AS region,
  list_transform(sources, lambda s: s.dataset) AS srcs, list_transform(sources, lambda s: s.update_time) AS upd
  FROM read_parquet('s3://overturemaps-us-west-2/release/{REL}/theme=places/type=place/*', hive_partitioning=1)
  WHERE bbox.xmin BETWEEN {x0} AND {x1} AND bbox.ymin BETWEEN {y0} AND {y1} AND operating_status = 'permanently_closed')
  TO 'raw/closed.parquet' (FORMAT parquet)""")
print(con.execute("SELECT count(*) FROM 'raw/closed.parquet'").fetchall())
