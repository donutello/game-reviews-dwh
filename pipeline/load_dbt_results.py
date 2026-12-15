"""Загрузка run_results.json из dbt (что собрано и проверено и с каким результатом) в meta.dbt_results."""

import json
from pathlib import Path

import psycopg

results = json.loads(Path("dbt/target/run_results.json").read_text())
run_at = results["metadata"]["generated_at"]
rows = [(run_at, r["unique_id"].split(".", 2)[-1], r["unique_id"].split(".")[0], r["status"],
         r.get("failures") or 0, round(r.get("execution_time") or 0, 2), (r.get("message") or "")[:300])
        for r in results["results"]]
with psycopg.connect() as con:
    con.execute("truncate meta.dbt_results")
    con.cursor().executemany("insert into meta.dbt_results values (%s, %s, %s, %s, %s, %s, %s)", rows)
print(f"{len(rows)} dbt results loaded")
