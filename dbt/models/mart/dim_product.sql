-- Измерение товара: каждый товар, у которого есть карточка или отзыв, с платформой и типом.
{{ config(indexes=[{'columns': ['product_hk'], 'unique': true}, {'columns': ['title']}]) }}
with stats as (
    select l.product_hk, count(*) as n_reviews, avg(s.rating)::numeric(3,2) as avg_rating,
           min(s.reviewed_at)::date as first_review, max(s.reviewed_at)::date as last_review
    from {{ ref('link_review') }} l join {{ ref('sat_review') }} s using (review_hk)
    group by l.product_hk
)
select h.product_hk, h.parent_asin,
       coalesce(p.title, '(без карточки) ' || h.parent_asin) as title,
       coalesce(p.platform_family, 'Не указана') as platform_family,
       coalesce(p.platform, 'Не указана') as platform,
       coalesce(p.product_type, 'Прочее') as product_type,
       p.store, p.price, p.release_date,
       coalesce(st.n_reviews, 0) as n_reviews, st.avg_rating, st.first_review, st.last_review
from {{ ref('hub_product') }} h
left join {{ ref('sat_product') }} p using (product_hk)
left join stats st using (product_hk)
