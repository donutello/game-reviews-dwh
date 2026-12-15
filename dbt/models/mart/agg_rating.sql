-- Дашборд: распределение оценок по платформам и типам товаров.
select f.rating, d.platform_family, d.product_type, f.verified_purchase, count(*) as n_reviews
from {{ ref('fact_review') }} f join {{ ref('dim_product') }} d using (product_hk)
group by 1, 2, 3, 4
