select model_run, method, description, trained_at, is_production, params from {{ source('ml', 'model_runs') }}
