-- Ссылочная целостность с карточками товаров: отзывы о товарах без карточки.
{{ config(severity='warn') }}
select l.review_hk from {{ ref('link_review') }} l
left join {{ ref('sat_product') }} p using (product_hk)
where p.product_hk is null
