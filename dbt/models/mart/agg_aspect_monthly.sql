-- Дашборд, вкладка «Причины»: упоминания каждого аспекта по месяцам и срезам. Сетка плотная (строки с нулём
-- сохраняются), и каждая строка несёт число отзывов с предсказаниями в своём срезе, поэтому
-- доля = sum(n_mentions) / sum(n_predicted) остаётся верной при любом фильтре и группировке по аспекту.
with base as (
    select f.month, d.platform_family, d.product_type, f.verified_purchase, count(f.neg_set) as n_predicted
    from {{ ref('fact_review') }} f join {{ ref('dim_product') }} d using (product_hk)
    group by 1, 2, 3, 4 having count(f.neg_set) > 0
), mentions as (
    select fa.month, d.platform_family, d.product_type, fa.verified_purchase, fa.aspect_id, fa.polarity, count(*) as n
    from {{ ref('fact_review_aspect') }} fa join {{ ref('dim_product') }} d using (product_hk)
    group by 1, 2, 3, 4, 5, 6
)
select b.month, b.platform_family, b.product_type, b.verified_purchase,
       a.aspect_id, a.aspect_ru, a.aspect_group, pol.polarity,
       case pol.polarity when 'neg' then 'Недовольство' else 'Похвала' end as polarity_ru,
       coalesce(m.n, 0) as n_mentions, b.n_predicted
from base b
cross join {{ ref('dim_aspect') }} a
cross join (values ('neg'), ('pos')) as pol(polarity)
left join mentions m on m.month = b.month and m.platform_family = b.platform_family and m.product_type = b.product_type
     and m.verified_purchase is not distinct from b.verified_purchase and m.aspect_id = a.aspect_id and m.polarity = pol.polarity
