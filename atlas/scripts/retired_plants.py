"""Power plants in the map region whose generators are all retired, from EIA-860 as published by PUDL (Catalyst Cooperative, open data)."""
import duckdb, pickle, json
U = pickle.load(open("raw/union.pkl", "rb")); x0, y0, x1, y1 = U.bounds
con = duckdb.connect(); con.execute("INSTALL httpfs; LOAD httpfs;")
B = "https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/nightly/"
rows = con.execute(f"""
WITH latest AS (SELECT plant_id_eia, generator_id, arg_max(operational_status, report_date) st, max(report_date) last_rep,
                       arg_max(generator_retirement_date, report_date) ret, arg_max(capacity_mw, report_date) mw, arg_max(fuel_type_code_pudl, report_date) fuel
                FROM '{B}core_eia860__scd_generators.parquet' GROUP BY 1, 2),
plants AS (SELECT plant_id_eia, count(*) n, sum(CASE WHEN st = 'retired' THEN 1 ELSE 0 END) nret, max(ret) last_ret, sum(mw) mw, sum(CASE WHEN st = 'retired' THEN mw ELSE 0 END) mwret, string_agg(DISTINCT fuel, ', ') fuels, string_agg(DISTINCT CASE WHEN st = 'retired' THEN fuel END, ', ') fuels_ret
           FROM latest GROUP BY 1)
SELECT p.plant_id_eia, e.plant_name_eia, e.city, e.state, e.latitude, e.longitude, p.n, p.nret, p.last_ret, p.mw, p.fuels, p.mwret, p.fuels_ret
FROM plants p JOIN '{B}core_eia__entity_plants.parquet' e USING (plant_id_eia)
WHERE (p.nret = p.n OR p.mwret >= 50) AND e.latitude BETWEEN {y0} AND {y1} AND e.longitude BETWEEN {x0} AND {x1}""").fetchall()
out = [dict(zip(["id", "name", "city", "state", "lat", "lon", "gens", "retired", "last_retired", "mw", "fuels", "mw_retired", "fuels_retired"], [str(v) if v is not None and i == 8 else v for i, v in enumerate(r)])) for r in rows]
json.dump(out, open("raw/more/retired_plants.json", "w")); print("retired or partly retired plants in region", len(out), "partly:", sum(o["retired"] < o["gens"] for o in out)); print(out[:3])
