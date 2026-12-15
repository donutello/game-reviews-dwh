-- Дашборд, вкладка «Данные»: отзывы, текст которых противоречит оценке, — проверка качества данных, которую даёт модель.
with f as (
    select f.*, (f.neg_set && array[1, 2, 11, 14]::smallint[]) as broken
    from {{ ref('fact_review') }} f where f.neg_set is not null
)
select case when f.rating = 5 and f.broken then '5★, но товар не работает'
            else '1★ без единой жалобы' end as kind,
       f.review_hk, f.month, f.rating, d.title, d.platform_family, d.product_type,
       s.title as review_title, left(s.text, 400) as review_text, f.n_neg, f.n_pos
from f
join {{ ref('dim_product') }} d using (product_hk)
join {{ ref('sat_review') }} s using (review_hk)
where (f.rating = 5 and f.broken) or (f.rating = 1 and f.n_neg = 0 and f.n_pos > 0)
