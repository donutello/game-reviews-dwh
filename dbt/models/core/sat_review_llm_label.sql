-- Сателлит: разметка, которую языковые модели дали отзывам выборок (train, dev, control).
select review_id as review_hk, sample_set, model, neg, pos, now() as load_ts
from {{ source('ml', 'llm_labels') }}
