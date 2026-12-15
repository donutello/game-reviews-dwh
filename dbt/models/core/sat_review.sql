-- Сателлит: содержание отзыва. Из повторов сохраняется копия с наибольшим числом голосов «полезно».
{{ config(indexes=[{'columns': ['review_hk'], 'unique': true}]) }}
select distinct on (review_hk)
    review_hk, now() as load_ts,
    md5(concat_ws('|', rating, title, text, helpful_vote, verified_purchase)) as hashdiff,
    asin, reviewed_at, rating, title, text, length(coalesce(text, '')) as text_length,
    helpful_vote, verified_purchase, n_images
from {{ ref('stg_reviews') }}
order by review_hk, helpful_vote desc
