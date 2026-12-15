-- Дашборд, вкладка «Товар»: отзывы, оценки и жалобы по месяцам для товаров с 30 и более отзывами.
{{ config(indexes=[{'columns': ['title']}]) }}
select d.product_hk, d.title, d.platform_family, d.product_type, d.release_date, f.month,
       count(*) as n_reviews, sum(f.rating) as sum_rating, count(*) filter (where f.is_low) as n_low,
       count(f.neg_set) as n_predicted, count(*) filter (where f.has_complaint) as n_complaint
from {{ ref('fact_review') }} f join {{ ref('dim_product') }} d using (product_hk)
where d.n_reviews >= 30
group by 1, 2, 3, 4, 5, 6
