-- Факт-мост: одна строка на отзыв и аспект, который в нём хвалят или ругают (по основной модели).
{{ config(indexes=[{'columns': ['product_hk']}, {'columns': ['aspect_id', 'polarity']}]) }}
select f.review_hk, f.product_hk, f.month, f.rating, f.verified_purchase, a.aspect_id, 'neg' as polarity, f.neg[a.aspect_id] as prob
from {{ ref('fact_review') }} f cross join lateral unnest(f.neg_set) as a(aspect_id)
union all
select f.review_hk, f.product_hk, f.month, f.rating, f.verified_purchase, a.aspect_id, 'pos' as polarity, f.pos[a.aspect_id] as prob
from {{ ref('fact_review') }} f cross join lateral unnest(f.pos_set) as a(aspect_id)
