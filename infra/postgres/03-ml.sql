-- Таблицы, которые заполняют скрипты на Python (разметка, предсказания, оценка, статистика). dbt читает их как источники.
\connect warehouse
create schema if not exists analysis;
create table if not exists ml.model_runs (
    model_run text primary key, method text not null, description text, trained_at timestamp default now(),
    is_production boolean default false, params jsonb);
create table if not exists ml.predictions (           -- одна строка на отзыв и запуск модели
    review_id text not null, model_run text not null,
    neg real[] not null, pos real[] not null,          -- вероятность жалобы / похвалы для каждого aspect_id
    neg_set smallint[] not null, pos_set smallint[] not null,  -- aspect_id, где этот ответ самый вероятный
    primary key (model_run, review_id));
create table if not exists ml.llm_labels (
    review_id text not null, sample_set text not null, model text not null, neg text[], pos text[],
    primary key (model, review_id));
create table if not exists ml.model_eval (
    method text, model_run text, aspect text, polarity text, precision real, recall real, f1 real, support int,
    evaluated_on text, n int);
create table if not exists analysis.product_segments (
    product_hk text primary key, n_reviews int, avg_rating real,
    factor_1 real, factor_2 real, factor_3 real, cluster int, cluster_name text);
create table if not exists analysis.segment_factors (factor text, aspect text, loading real);
create table if not exists analysis.discriminant (aspect text, polarity text, coefficient real, mean_low real, mean_high real);
create table if not exists meta.dbt_results (run_at timestamp, node text, resource_type text, status text, failures int, seconds real, message text);
create table if not exists meta.benchmarks (run_at timestamp, experiment text, variant text, engine text, query text, seconds real, rows bigint, note text);
create table if not exists meta.storage_sizes (measured_at timestamp, layer text, object text, rows bigint, table_bytes bigint, index_bytes bigint);
create table if not exists stream.predictions (
    review_id text, parent_asin text, rating int, reviewed_at timestamp, neg_set smallint[], pos_set smallint[],
    kafka_partition int, kafka_offset bigint, produced_at timestamp, processed_at timestamp default now());
