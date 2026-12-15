-- Сателлит: что каждый метод или версия модели говорит об отзыве. Новый запуск модели добавляет строки рядом с
-- прежними, а не перезаписывает их; ради этой истории слой core построен по Data Vault.
{{ config(materialized='incremental', unique_key=['review_hk', 'model_run'],
          indexes=[{'columns': ['model_run', 'review_hk'], 'unique': true}]) }}
select review_id as review_hk, model_run, now() as load_ts, neg, pos, neg_set, pos_set
from {{ source('ml', 'predictions') }}
{% if is_incremental() %}
where model_run not in (select distinct model_run from {{ this }})
{% endif %}
