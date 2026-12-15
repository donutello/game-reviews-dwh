-- Измерение-календарь, охватывающее все даты отзывов.
select to_char(d, 'YYYYMMDD')::int as date_key, d::date as date, date_trunc('month', d)::date as month,
       extract(year from d)::int as year, extract(quarter from d)::int as quarter, extract(month from d)::int as month_number
from generate_series('1998-01-01'::date, '2023-12-31'::date, interval '1 day') d
