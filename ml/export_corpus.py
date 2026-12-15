"""Все отзывы категории в виде входа модели — для предсказаний по всему корпусу на машине с видеокартой.

Те же идентификаторы и тот же входной текст, что у размеченных выборок (llm/sample.py, ml/common.model_input).
Пишет data/work/gpu/corpus.parquet (id, текст) и emb_sample.parquet — отзывы, векторы которых попадают в pgvector.
"""

import duckdb

from ml.common import ROOT

RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "work" / "gpu" / "corpus.parquet"
SAMPLE = OUT.with_name("emb_sample.parquet")

con = duckdb.connect()
con.execute(f"""
    copy (
        with reviews as (
            select md5(user_id || '|' || parent_asin || '|' || timestamp::varchar) as id,
                   any_value(title) as title, any_value(text) as text, parent_asin
            from read_json('{RAW}/amazon-videogames-reviews.jsonl.gz', format = 'newline_delimited')
            group by user_id, parent_asin, timestamp
        ), products as (
            select parent_asin, title as product,
                   case when list_contains(categories, 'Accessories') then 'accessory'
                        when list_contains(categories, 'Consoles') then 'console'
                        when list_contains(categories, 'Games') or list_contains(categories, 'Downloadable Content') then 'game'
                        else 'other' end as product_type
            from read_json('{RAW}/amazon-videogames-meta.jsonl.gz', format = 'newline_delimited',
                           columns = {{parent_asin: 'VARCHAR', title: 'VARCHAR', categories: 'VARCHAR[]'}})
        )
        select r.id,
               coalesce(p.product_type, 'unknown') || ' | ' || left(coalesce(p.product, ''), 100) || ' | ' ||
               coalesce(r.title, '') || ' | ' || replace(coalesce(r.text, ''), '<br />', ' ') as text
        from reviews r left join products p using (parent_asin)
    ) to '{OUT}' (format parquet, compression zstd)""")
print(con.execute(f"select count(*), count(distinct id) from '{OUT}'").fetchall())
# Идентификаторы — хеши md5, поэтому первые 100 тысяч по id — равномерная выборка, одинаковая при каждом запуске.
con.execute(f"copy (select * from '{OUT}' order by id limit 100000) to '{SAMPLE}' (format parquet, compression zstd)")
