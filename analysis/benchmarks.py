"""Эксперименты с хранением: одни и те же вопросы к разным способам хранения и движкам.

1. JSONB в staging против нормализованного ядра (PostgreSQL);
2. полнотекстовый поиск по 4,6 млн текстов отзывов: последовательный просмотр против индекса GIN по столбцу tsvector;
3. PostgreSQL против DuckDB (файлы Parquet зоны curated) на одних и тех же аналитических запросах
   (те же запросы в Spark SQL выполняет pipeline/spark_bench.py);
4. pgvector: ближайшие соседи среди векторов отзывов, точный перебор против индекса HNSW (если векторы загружены).
Каждое время — медиана 3 запусков после одного прогревочного; результаты пишутся в meta.benchmarks.
Запуск: python -m analysis.benchmarks [jsonb] [fts] [engines] [vector]
"""

import statistics
import sys
import time
from pathlib import Path

import duckdb
import psycopg

LAKE = Path("data/work/lake/curated")
RUNS = 3

QUERIES = {
    "Отзывов и средняя оценка по годам": (
        "select extract(year from reviewed_at) y, count(*), avg(rating) from core.sat_review group by 1 order by 1",
        "select year(ts) y, count(*), avg(rating) from reviews group by 1 order by 1"),
    "Топ-10 товаров по числу отзывов": (
        "select l.product_hk, count(*) n from core.link_review l group by 1 order by n desc limit 10",
        "select parent_asin, count(*) n from reviews group by 1 order by n desc limit 10"),
    "Доля низких оценок у подтверждённых покупок": (
        "select verified_purchase, avg((rating <= 2)::int) from core.sat_review group by 1",
        "select verified_purchase, avg((rating <= 2)::int) from reviews group by 1"),
    "Средняя длина текста по оценкам": (
        "select rating, avg(length(text)) from core.sat_review group by 1 order by 1",
        "select rating, avg(length(text)) from reviews group by 1 order by 1"),
}


def timed(run):
    run()  # прогревочный запуск
    times = []
    for _ in range(RUNS):
        t = time.perf_counter()
        rows = run()
        times.append(time.perf_counter() - t)
    return statistics.median(times), rows


def record(con, experiment, variant, engine, query, seconds, rows, note=""):
    con.execute("insert into meta.benchmarks values (now(), %s, %s, %s, %s, %s, %s, %s)",
                (experiment, variant, engine, query, seconds, rows, note))
    print(f"{experiment:10s} {engine:22s} {query[:45]:45s} {seconds:8.3f}s", flush=True)


def pg_query(con, sql):
    return lambda: len(con.execute(sql).fetchall())


def jsonb(con):
    con.execute("delete from meta.benchmarks where experiment = 'jsonb'")
    pairs = {
        "Средняя оценка по годам": (
            "select extract(year from to_timestamp((record->>'timestamp')::bigint/1000)) y, avg((record->>'rating')::numeric) "
            "from staging.reviews_raw group by 1",
            "select extract(year from reviewed_at) y, avg(rating) from core.sat_review group by 1"),
        "Отзывы с фото у подтверждённых покупок": (
            "select count(*) from staging.reviews_raw where (record->>'verified_purchase')::boolean "
            "and jsonb_array_length(record->'images') > 0",
            "select count(*) from core.sat_review where verified_purchase and n_images > 0"),
    }
    for q, (raw, core) in pairs.items():
        for engine, sql in (("PostgreSQL: JSONB (staging)", raw), ("PostgreSQL: таблица (core)", core)):
            s, n = timed(pg_query(con, sql))
            record(con, "jsonb", "", engine, q, s, n)


def fts(con):
    con.execute("delete from meta.benchmarks where experiment = 'fts'")
    con.execute("""create table if not exists mart.review_search as
                   select review_hk, to_tsvector('english', coalesce(title, '') || ' ' || coalesce(text, '')) as doc
                   from core.sat_review""")
    query = "Поиск «refund» в 4,6 млн отзывов"
    sql = "select count(*) from mart.review_search where doc @@ plainto_tsquery('english', 'refund')"
    con.execute("drop index if exists mart.review_search_doc")
    con.execute("set max_parallel_workers_per_gather = 4")
    s, n = timed(pg_query(con, sql))
    record(con, "fts", "без индекса", "PostgreSQL: без индекса", query, s, n)
    t = time.perf_counter()
    con.execute("create index review_search_doc on mart.review_search using gin (doc)")
    build = time.perf_counter() - t
    con.execute("analyze mart.review_search")
    s, n = timed(pg_query(con, sql))
    record(con, "fts", "GIN", "PostgreSQL: индекс GIN", query, s, n, f"индекс строится {build:.0f} с")
    s2, n2 = timed(pg_query(con, "select count(*) from core.sat_review where text ilike '%refund%'"))
    record(con, "fts", "ILIKE", "PostgreSQL: ILIKE", query, s2, n2)


def engines(con):
    con.execute("delete from meta.benchmarks where experiment = 'engines' and engine in ('PostgreSQL', 'DuckDB')")
    duck = duckdb.connect()
    duck.execute(f"create view reviews as select * from read_parquet('{LAKE}/reviews/*/*.parquet', hive_partitioning = true)")
    for q, (pg_sql, duck_sql) in QUERIES.items():
        s, n = timed(pg_query(con, pg_sql))
        record(con, "engines", "", "PostgreSQL", q, s, n)
        s, n = timed(lambda: len(duck.execute(duck_sql).fetchall()))
        record(con, "engines", "", "DuckDB", q, s, n)


def vector(con):
    if not con.execute("select to_regclass('mart.review_embedding')").fetchone()[0]:
        print("no embeddings loaded; skipping")
        return
    con.execute("delete from meta.benchmarks where experiment = 'vector'")
    probe = con.execute("select embedding from mart.review_embedding order by review_hk limit 1 offset 1000").fetchone()[0]
    sql = "select review_hk from mart.review_embedding order by embedding <=> %s limit 10"
    con.execute("drop index if exists mart.review_embedding_hnsw")
    con.execute("set enable_indexscan = off")
    s, n = timed(lambda: len(con.execute(sql, (probe,)).fetchall()))
    record(con, "vector", "точный", "pgvector: полный перебор", "10 ближайших отзывов", s, n)
    con.execute("set enable_indexscan = on")
    con.execute("set maintenance_work_mem = '2GB'")
    t = time.perf_counter()
    con.execute("create index review_embedding_hnsw on mart.review_embedding using hnsw (embedding halfvec_cosine_ops)")
    build = time.perf_counter() - t
    s, n = timed(lambda: len(con.execute(sql, (probe,)).fetchall()))
    record(con, "vector", "HNSW", "pgvector: индекс HNSW", "10 ближайших отзывов", s, n, f"индекс строится {build:.0f} с")


if __name__ == "__main__":
    steps = sys.argv[1:] or ["jsonb", "fts", "engines", "vector"]
    with psycopg.connect(autocommit=True) as con:
        for step in steps:
            globals()[step](con)
