-- Дашборд, вкладка «Товар»: упоминания каждого аспекта по месяцам для товаров с 30 и более отзывами.
{{ config(indexes=[{'columns': ['title']}]) }}
select d.product_hk, d.title, d.platform_family, d.product_type, fa.month, a.aspect_ru, a.aspect_group,
       case fa.polarity when 'neg' then 'Недовольство' else 'Похвала' end as polarity_ru, count(*) as n_mentions
from {{ ref('fact_review_aspect') }} fa
join {{ ref('dim_product') }} d using (product_hk)
join {{ ref('dim_aspect') }} a using (aspect_id)
where d.n_reviews >= 30
group by 1, 2, 3, 4, 5, 6, 7, 8
