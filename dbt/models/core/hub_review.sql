-- Хаб: одна строка на отзыв (бизнес-ключ: пользователь, товар, время). В staging повторы источника сохраняются —
-- те же, что Spark удаляет в озере; здесь каждый из них схлопывается в один отзыв.
{{ config(indexes=[{'columns': ['review_hk'], 'unique': true}]) }}
select distinct on (review_hk)
    review_hk, user_id, parent_asin, timestamp_ms,
    now() as load_ts, 'amazon_reviews_2023/Video_Games.jsonl.gz' as record_source
from {{ ref('stg_reviews') }}
order by review_hk
