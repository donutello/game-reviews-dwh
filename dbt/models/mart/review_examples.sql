-- Дашборд: отзывы, в которых модель уверена больше всего, по товару, аспекту и тональности (до 10 на каждое сочетание).
{{ config(indexes=[{'columns': ['product_hk']}, {'columns': ['aspect_ru']}]) }}
with ranked as (
    select fa.*, row_number() over (partition by fa.product_hk, fa.aspect_id, fa.polarity order by fa.prob desc, fa.review_hk) as rn
    from {{ ref('fact_review_aspect') }} fa
)
select r.product_hk, d.title, d.platform_family, d.product_type, a.aspect_ru, a.aspect_group,
       case r.polarity when 'neg' then 'Недовольство' else 'Похвала' end as polarity_ru,
       round(r.prob::numeric, 3) as prob, r.rating, r.month, s.title as review_title,
       left(s.text, 500) as review_text
from ranked r
join {{ ref('dim_aspect') }} a using (aspect_id)
join {{ ref('dim_product') }} d using (product_hk)
join {{ ref('sat_review') }} s using (review_hk)
where r.rn <= 10
