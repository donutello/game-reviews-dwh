-- Таблицы приёма данных хранилища. Spark очищает и заново заполняет их, dbt читает.
\connect warehouse
create table if not exists staging.reviews_raw  (record jsonb not null, source_file text);
create table if not exists staging.products_raw (record jsonb not null, source_file text);
create table if not exists staging.ratings (user_id text, parent_asin text, rating double precision, "timestamp" bigint);
create table if not exists meta.load_log (loaded_at timestamp, job text, profile jsonb);
