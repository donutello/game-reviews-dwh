-- Дашборд, вкладка «Обзор»: отзывы и оценки по месяцам, платформам, типам товаров и признаку подтверждённой покупки.
select f.month, d.platform_family, d.product_type, f.verified_purchase,
       count(*) as n_reviews, sum(f.rating) as sum_rating,
       count(*) filter (where f.is_low) as n_low,
       count(*) filter (where f.rating = 5) as n_five,
       count(f.neg_set) as n_predicted,
       count(*) filter (where f.has_complaint) as n_complaint
from {{ ref('fact_review') }} f join {{ ref('dim_product') }} d using (product_hk)
group by 1, 2, 3, 4
