-- Факт отзыва: одна строка на отзыв с аспектами, найденными основной моделью (null, если предсказания нет).
{{ config(indexes=[{'columns': ['review_hk'], 'unique': true}, {'columns': ['product_hk']}, {'columns': ['month']}]) }}
with prod as (
    select p.review_hk, p.neg, p.pos, p.neg_set, p.pos_set
    from {{ ref('sat_review_prediction') }} p
    join {{ source('ml', 'model_runs') }} r on r.model_run = p.model_run and r.is_production
)
select l.review_hk, l.product_hk, l.user_hk,
       to_char(s.reviewed_at, 'YYYYMMDD')::int as date_key,
       s.reviewed_at, date_trunc('month', s.reviewed_at)::date as month,
       s.rating, s.rating <= 2 as is_low, s.verified_purchase, s.helpful_vote, s.text_length, s.n_images,
       p.neg, p.pos, p.neg_set, p.pos_set,
       cardinality(p.neg_set) as n_neg, cardinality(p.pos_set) as n_pos,
       cardinality(p.neg_set) > 0 as has_complaint
from {{ ref('link_review') }} l
join {{ ref('sat_review') }} s using (review_hk)
left join prod p using (review_hk)
