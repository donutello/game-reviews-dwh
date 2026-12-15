-- Полнота: у каждого отзыва staging есть строка в хабе (повторы схлопываются, ничего не теряется).
select s.review_hk from {{ ref('stg_reviews') }} s
left join {{ ref('hub_review') }} h using (review_hk)
where h.review_hk is null
