-- Дашборд, вкладка «Товар»: профиль аспектов каждого товара рядом со средним по его типу.
{{ config(indexes=[{'columns': ['product_hk']}, {'columns': ['title']}]) }}
with products as (
    select d.product_hk, d.title, d.platform_family, d.platform, d.product_type, d.n_reviews, d.avg_rating,
           count(f.neg_set) as n_predicted
    from {{ ref('dim_product') }} d join {{ ref('fact_review') }} f using (product_hk)
    where d.n_reviews >= 30
    group by 1, 2, 3, 4, 5, 6, 7 having count(f.neg_set) > 0
), mentions as (
    select product_hk, aspect_id, polarity, count(*) as n from {{ ref('fact_review_aspect') }} group by 1, 2, 3
), grid as (
    select p.*, a.aspect_id, a.aspect_ru, a.aspect_group, pol.polarity, coalesce(m.n, 0) as n_mentions
    from products p cross join {{ ref('dim_aspect') }} a cross join (values ('neg'), ('pos')) as pol(polarity)
    left join mentions m on m.product_hk = p.product_hk and m.aspect_id = a.aspect_id and m.polarity = pol.polarity
)
select g.*, case g.polarity when 'neg' then 'Недовольство' else 'Похвала' end as polarity_ru,
       g.n_mentions::real / g.n_predicted as share,
       sum(g.n_mentions) over w::real / sum(g.n_predicted) over w as type_share
from grid g
window w as (partition by g.product_type, g.aspect_id, g.polarity)
