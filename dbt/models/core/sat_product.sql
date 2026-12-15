-- Сателлит: карточка товара. Поля crawl_* собраны в 2023 году и никогда не используются как признаки.
{{ config(indexes=[{'columns': ['product_hk'], 'unique': true}]) }}
select
    {{ hash_key(['parent_asin']) }} as product_hk, now() as load_ts,
    md5(concat_ws('|', title, store, price, categories::text)) as hashdiff,
    title, store, main_category, platform_family, platform, product_type, price, release_date,
    crawl_average_rating, crawl_rating_number, categories
from {{ ref('stg_products') }}
