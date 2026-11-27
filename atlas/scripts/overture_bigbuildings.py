"""Overture buildings in the map region with a bounding box of at least ~1,000 m2: footprint size for the size rating."""
import duckdb, pickle, sys
REL = sys.argv[1] if len(sys.argv) > 1 else "2026-11-18.0"
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2'; SET geometry_always_xy = true;")
con.execute(f"""COPY (SELECT id, (bbox.xmin+bbox.xmax)/2 AS lon, (bbox.ymin+bbox.ymax)/2 AS lat,
   ST_Area_Spheroid(geometry) AS m2, height, num_floors, class, names.primary AS name
  FROM read_parquet('s3://overturemaps-us-west-2/release/{REL}/theme=buildings/type=building/*', hive_partitioning=1)
  WHERE bbox.xmin BETWEEN {x0} AND {x1} AND bbox.ymin BETWEEN {y0} AND {y1}
    AND (bbox.xmax-bbox.xmin)*(bbox.ymax-bbox.ymin)*111320*111320*0.76 >= 1000)
  TO 'raw/overture/bigbuildings.parquet' (FORMAT parquet)""")
print(con.execute("SELECT count(*), sum(CASE WHEN m2>=5000 THEN 1 ELSE 0 END), max(m2) FROM 'raw/overture/bigbuildings.parquet'").fetchall())
