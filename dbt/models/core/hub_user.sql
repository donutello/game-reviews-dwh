-- Хаб: одна строка на учётную запись автора отзывов.
{{ config(indexes=[{'columns': ['user_hk'], 'unique': true}]) }}
select {{ hash_key(['user_id']) }} as user_hk, user_id, now() as load_ts, 'amazon_reviews_2023' as record_source
from (select distinct user_id from {{ ref('stg_reviews') }}) u
