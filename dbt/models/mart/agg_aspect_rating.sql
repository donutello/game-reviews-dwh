-- Дашборд: как часто каждый аспект ругают или хвалят при каждой оценке. Оценки не используются при обучении модели,
-- поэтому то, что жалобы сосредоточены в низких оценках, — независимая проверка модели.
with base as (
    select f.rating, d.platform_family, d.product_type, count(f.neg_set) as n_predicted
    from {{ ref('fact_review') }} f join {{ ref('dim_product') }} d using (product_hk)
    group by 1, 2, 3 having count(f.neg_set) > 0
), mentions as (
    select fa.rating, d.platform_family, d.product_type, fa.aspect_id, fa.polarity, count(*) as n
    from {{ ref('fact_review_aspect') }} fa join {{ ref('dim_product') }} d using (product_hk)
    group by 1, 2, 3, 4, 5
)
select b.rating, b.platform_family, b.product_type, a.aspect_id, a.aspect_ru, a.aspect_group, pol.polarity,
       case pol.polarity when 'neg' then 'Недовольство' else 'Похвала' end as polarity_ru,
       coalesce(m.n, 0) as n_mentions, b.n_predicted
from base b
cross join {{ ref('dim_aspect') }} a
cross join (values ('neg'), ('pos')) as pol(polarity)
left join mentions m on m.rating = b.rating and m.platform_family = b.platform_family and m.product_type = b.product_type
     and m.aspect_id = a.aspect_id and m.polarity = pol.polarity
