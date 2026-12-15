-- Хаб: одна строка на товар (бизнес-ключ: parent_asin). Товары, которые встречаются только в отзывах, тоже сохраняются.
{{ config(indexes=[{'columns': ['product_hk'], 'unique': true}]) }}
select {{ hash_key(['parent_asin']) }} as product_hk, parent_asin, now() as load_ts, 'amazon_reviews_2023' as record_source
from (
    select parent_asin from {{ ref('stg_products') }}
    union
    select parent_asin from {{ ref('stg_reviews') }}
) keys
