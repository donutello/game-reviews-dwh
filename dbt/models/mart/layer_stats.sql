-- Дашборд, вкладка «Данные»: сколько строк на каждом слое, от исходного файла до витрин.
{{ config(materialized='table') }}
select 1 as step, 'Сырой файл (HDFS)' as layer, 'reviews.jsonl.gz' as object,
       (select (profile ->> 'raw_reviews')::bigint from {{ source('meta_log', 'load_log') }} where job = 'spark_lake' order by loaded_at desc limit 1) as n_rows
union all select 2, 'Озеро: curated Parquet', 'curated/reviews',
       (select (profile ->> 'curated_reviews')::bigint from {{ source('meta_log', 'load_log') }} where job = 'spark_lake' order by loaded_at desc limit 1)
union all select 3, 'Staging (JSONB)', 'staging.reviews_raw', (select count(*) from {{ source('staging', 'reviews_raw') }})
union all select 4, 'Core: hub_review', 'core.hub_review', (select count(*) from {{ ref('hub_review') }})
union all select 5, 'Core: предсказания модели', 'core.sat_review_prediction', (select count(*) from {{ ref('sat_review_prediction') }})
union all select 6, 'Mart: fact_review', 'mart.fact_review', (select count(*) from {{ ref('fact_review') }})
union all select 7, 'Mart: fact_review_aspect', 'mart.fact_review_aspect', (select count(*) from {{ ref('fact_review_aspect') }})
