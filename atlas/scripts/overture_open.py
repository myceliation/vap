"""All Overture Maps places in the map region (name, status, category, point): used to tell whether an unverified site is still listed as operating."""
import duckdb, pickle, sys
REL = sys.argv[1] if len(sys.argv) > 1 else "2026-11-18.0"
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
con.execute(f"""COPY (SELECT id, names.primary AS name, basic_category AS cat, coalesce(operating_status, 'open') AS status, confidence,
  bbox.xmin AS lon, bbox.ymin AS lat, list_transform(sources, lambda s: s.dataset) AS srcs, websites[1] AS web, addresses[1].freeform AS addr
  FROM read_parquet('s3://overturemaps-us-west-2/release/{REL}/theme=places/type=place/*', hive_partitioning=1)
  WHERE bbox.xmin BETWEEN {x0} AND {x1} AND bbox.ymin BETWEEN {y0} AND {y1} AND names.primary IS NOT NULL)
  TO 'raw/overture/all.parquet' (FORMAT parquet)""")
print(con.execute("SELECT status, count(*) FROM 'raw/overture/all.parquet' GROUP BY 1").fetchall())
