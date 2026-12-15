-- Выпуск набора только с оценками; по нему проверяется, что файл отзывов охватывает тех же пользователей и товары.
select user_id, parent_asin, rating::int as rating, "timestamp" as timestamp_ms,
       {{ hash_key(["user_id", "parent_asin", "\"timestamp\"::text"]) }} as review_hk
from {{ source('staging', 'ratings') }}
