{{ config(materialized="view") }}
-- Дашборд, вкладка «Сегменты»: факторные оценки и кластеры k-средних для товаров (analysis/segments.py).
select s.*, d.title, d.platform_family, d.product_type
from {{ source('analysis', 'product_segments') }} s join {{ ref('dim_product') }} d using (product_hk)
