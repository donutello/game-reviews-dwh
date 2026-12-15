-- Дашборд, вкладка «Качество модели»: средняя оценка в зависимости от числа жалоб, найденных моделью в тексте.
-- Модель не видит оценок, поэтому падающая линия — независимый признак того, что она верно находит жалобы.
select case when n_neg >= 3 then '3 и более' else n_neg::text end as complaints,
       least(n_neg, 3) as complaints_order, d.platform_family, d.product_type,
       count(*) as n_reviews, sum(f.rating) as sum_rating, count(*) filter (where f.is_low) as n_low
from {{ ref('fact_review') }} f join {{ ref('dim_product') }} d using (product_hk)
where f.neg_set is not null
group by 1, 2, 3, 4
