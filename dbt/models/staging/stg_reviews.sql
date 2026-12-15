-- Типизированное представление над исходным JSON отзывов. Здесь ничего не удаляется: повторы разрешаются в core.
select
    record ->> 'user_id'                                        as user_id,
    record ->> 'parent_asin'                                    as parent_asin,
    record ->> 'asin'                                           as asin,
    (record ->> 'timestamp')::bigint                            as timestamp_ms,
    to_timestamp((record ->> 'timestamp')::bigint / 1000.0)     as reviewed_at,
    (record ->> 'rating')::numeric::int                         as rating,
    record ->> 'title'                                          as title,
    replace(record ->> 'text', '<br />', ' ')                   as text,
    coalesce((record ->> 'helpful_vote')::int, 0)               as helpful_vote,
    (record ->> 'verified_purchase')::boolean                   as verified_purchase,
    coalesce(jsonb_array_length(record -> 'images'), 0)         as n_images,
    {{ hash_key(["(record ->> 'user_id')", "(record ->> 'parent_asin')", "(record ->> 'timestamp')"]) }} as review_hk
from {{ source('staging', 'reviews_raw') }}
