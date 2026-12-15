-- Типизированное представление над карточками товаров. Платформа и тип товара выводятся из пути категорий Amazon.
with p as (
    select
        record ->> 'parent_asin'        as parent_asin,
        record ->> 'title'              as title,
        record ->> 'main_category'      as main_category,
        record ->> 'store'              as store,
        record -> 'categories'          as categories,
        record -> 'categories' ->> 1    as cat1,
        record -> 'categories' ->> 2    as cat2,
        record -> 'categories' ->> 3    as cat3,
        record -> 'details' ->> 'Release date' as release_date_text,
        case when record ->> 'price' ~ '^[0-9]+(\.[0-9]+)?$' then (record ->> 'price')::numeric end as price,
        (record ->> 'average_rating')::numeric  as crawl_average_rating,
        (record ->> 'rating_number')::int       as crawl_rating_number
    from {{ source('staging', 'products_raw') }}
)
select
    parent_asin, title, main_category, store, categories, price, crawl_average_rating, crawl_rating_number,
    case when release_date_text ~ '^[A-Z][a-z]+ [0-9]{1,2}, [0-9]{4}$'
         then to_date(release_date_text, 'FMMonth FMDD, YYYY') end as release_date,
    case
        when cat1 = 'Nintendo Switch' or cat2 = 'Nintendo Systems'                         then 'Nintendo'
        when cat1 in ('PlayStation 4', 'PlayStation 5', 'PlayStation Digital Content')
             or cat2 in ('PlayStation Systems', 'PlayStation Network')                     then 'PlayStation'
        when cat1 in ('Xbox One', 'Xbox Series X & S', 'Xbox Digital Content')
             or cat2 in ('Xbox Systems', 'Xbox Live')                                      then 'Xbox'
        when cat1 = 'PC'                                                                   then 'PC'
        when cat1 = 'Mac'                                                                  then 'Mac'
        when cat2 = 'Sega Systems'                                                         then 'Sega'
        when cat1 = 'Virtual Reality'                                                      then 'VR'
        when cat1 = 'Legacy Systems'                                                       then 'Другие ретро-системы'
        else 'Не указана'
    end as platform_family,
    case when cat1 = 'Legacy Systems' then coalesce(cat3, cat2) else coalesce(cat1, 'Не указана') end as platform,
    case
        when categories ? 'Accessories' or categories ? 'PlayStation VR Hardware' then 'Аксессуары'
        when categories ? 'Consoles' or categories ? 'Standalone Hardware'       then 'Консоли и устройства'
        when categories ? 'Downloadable Content'                                 then 'Дополнения (DLC)'
        when categories ? 'Games'                                                then 'Игры'
        else 'Прочее'
    end as product_type
from p
