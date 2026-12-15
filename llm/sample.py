"""Выборки отзывов для разметки языковыми моделями.

Идентификатор отзыва — md5(user_id|parent_asin|timestamp_ms): тот же ключ, что в хранилище (core.hub_review),
поэтому разметка и предсказания соединяются с хранилищем.

  pilot    300  отзывы до 2022 года, по 60 на оценку: проверка перечня аспектов
  train  40000  отзывы до 2022 года, низкие оценки с повышенной долей: на них учится ученик
  dev     2000  отзывы до 2022 года, так же: выбор эпохи и веса учителей
  control 1000  отзывы 2022-2023 годов, по 200 на оценку: эталон, который размечает панель сильных моделей

Запуск: python -m llm.sample   (пишет data/work/samples/*.jsonl)
"""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "work" / "samples"

# доля каждой оценки в train/dev: низкие оценки встречаются реже, но на них приходится большинство жалоб
TRAIN_SHARE = {1: 0.20, 2: 0.15, 3: 0.15, 4: 0.20, 5: 0.30}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"""
        create table reviews as
        select md5(user_id || '|' || parent_asin || '|' || timestamp::varchar) as id,
               any_value(rating)::int as rating, any_value(title) as title, any_value(text) as text,
               parent_asin, to_timestamp(timestamp / 1000) as ts
        from read_json('{RAW}/amazon-videogames-reviews.jsonl.gz', format = 'newline_delimited')
        group by user_id, parent_asin, timestamp""")
    con.execute(f"""
        create table products as
        select parent_asin, title as product,
               case when list_contains(categories, 'Accessories') then 'accessory'
                    when list_contains(categories, 'Consoles') then 'console'
                    when list_contains(categories, 'Games') or list_contains(categories, 'Downloadable Content') then 'game'
                    else 'other' end as product_type
        from read_json('{RAW}/amazon-videogames-meta.jsonl.gz', format = 'newline_delimited',
                       columns = {{parent_asin: 'VARCHAR', title: 'VARCHAR', categories: 'VARCHAR[]'}})""")
    con.execute("""
        create table pool as
        select r.*, p.product, p.product_type, hash(r.id || 'seed-2026') as u
        from reviews r join products p using (parent_asin)
        where length(trim(coalesce(r.text, ''))) > 0""")

    def draw(name, where, per_star, exclude):
        parts = []
        for star, n in per_star.items():
            parts.append(f"""(select * from pool where rating = {star} and ({where})
                              and id not in (select id from taken) order by u limit {n})""")
        con.execute(f"create or replace table s_{name} as " + " union all ".join(parts))
        con.execute(f"insert into taken select id from s_{name}")
        con.execute(f"""copy (select id, rating, title, text, product, product_type, parent_asin, ts::varchar as ts
                              from s_{name} order by u)
                        to '{OUT}/{name}.jsonl' (format json)""")
        n = con.execute(f"select count(*) from s_{name}").fetchone()[0]
        print(f"{name}: {n} reviews")

    con.execute("create table taken (id varchar)")
    before, after = "ts < '2022-01-01'", "ts >= '2022-01-01'"
    draw("control", after, {s: 200 for s in range(1, 6)}, None)
    draw("pilot", before, {s: 60 for s in range(1, 6)}, None)
    draw("dev", before, {s: round(2000 * w) for s, w in TRAIN_SHARE.items()}, None)
    draw("train", before, {s: round(40000 * w) for s, w in TRAIN_SHARE.items()}, None)


if __name__ == "__main__":
    main()
