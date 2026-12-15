"""Объём каждой таблицы хранилища (данные и индексы) в meta.storage_sizes."""

import psycopg

SQL = """
select n.nspname as layer, c.relname as object, c.reltuples::bigint as rows,
       pg_table_size(c.oid) as table_bytes, pg_indexes_size(c.oid) as index_bytes
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where c.relkind in ('r', 'm') and n.nspname in ('staging', 'core', 'mart', 'ml', 'stream', 'analysis')
  and pg_table_size(c.oid) > 1024 * 1024
"""
with psycopg.connect() as con:
    con.execute("analyze")
    con.execute("delete from meta.storage_sizes where layer not like 'HDFS%'")
    con.execute(f"insert into meta.storage_sizes select now(), layer, object, rows, table_bytes, index_bytes from ({SQL}) s")
    for row in con.execute("select layer, object, rows, pg_size_pretty(table_bytes), pg_size_pretty(index_bytes) "
                           "from meta.storage_sizes order by table_bytes desc limit 15"):
        print(*row)
