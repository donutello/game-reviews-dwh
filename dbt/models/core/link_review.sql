-- Связь: какой пользователь написал какой отзыв о каком товаре.
{{ config(indexes=[{'columns': ['review_hk'], 'unique': true}, {'columns': ['product_hk']}]) }}
select
    md5(review_hk || '|' || md5(parent_asin) || '|' || md5(user_id)) as link_hk,
    review_hk, md5(parent_asin) as product_hk, md5(user_id) as user_hk,
    now() as load_ts, 'amazon_reviews_2023' as record_source
from {{ ref('hub_review') }}
