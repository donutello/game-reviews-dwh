"""Что показывает дашборд: наборы данных (витрины), сохранённые метрики, графики и их место на вкладках.

dashboard/build.py превращает это описание в пакет импорта Superset (YAML) и импортирует его, поэтому весь дашборд
хранится в git и пересобирается с нуля в точности таким же.
"""

# ---------- наборы данных: по одному на витрину; метрики — выражения SQL над таблицей ----------
SHARE = "SUM(n_mentions)::float / NULLIF(SUM(n_predicted), 0)"

DATASETS = {
    "agg_monthly": dict(schema="mart", dttm="month", cols={
        "month": "Месяц", "platform_family": "Платформа", "product_type": "Тип товара", "verified_purchase": "Подтверждённая покупка"},
        metrics={
            "reviews": ("Отзывов", "SUM(n_reviews)", ",d"),
            "avg_rating": ("Средняя оценка", "SUM(sum_rating)::float / NULLIF(SUM(n_reviews), 0)", ".2f"),
            "share_low": ("Доля оценок 1–2★", "SUM(n_low)::float / NULLIF(SUM(n_reviews), 0)", ".1%"),
            "share_complaint": ("Доля отзывов с жалобами", "SUM(n_complaint)::float / NULLIF(SUM(n_predicted), 0)", ".1%"),
        }),
    "agg_rating": dict(schema="mart", cols={
        "rating": "Оценка", "platform_family": "Платформа", "product_type": "Тип товара", "verified_purchase": "Подтверждённая покупка"},
        metrics={"reviews": ("Отзывов", "SUM(n_reviews)", ",d")}),
    "dim_product": dict(schema="mart", cols={
        "title": "Товар", "platform_family": "Платформа", "platform": "Консоль/система", "product_type": "Тип товара",
        "n_reviews": "Отзывов"},
        metrics={"products": ("Товаров", "COUNT(*)", ",d")}),
    "agg_aspect_monthly": dict(schema="mart", dttm="month", cols={
        "month": "Месяц", "platform_family": "Платформа", "product_type": "Тип товара", "verified_purchase": "Подтверждённая покупка",
        "aspect_ru": "Аспект", "aspect_group": "Группа аспектов", "polarity_ru": "Тональность"},
        metrics={"share": ("Доля отзывов", SHARE, ".1%"), "mentions": ("Упоминаний", "SUM(n_mentions)", ",d")}),
    "agg_aspect_rating": dict(schema="mart", cols={
        "rating": "Оценка", "platform_family": "Платформа", "product_type": "Тип товара",
        "aspect_ru": "Аспект", "aspect_group": "Группа аспектов", "polarity_ru": "Тональность"},
        metrics={"share": ("Доля отзывов", SHARE, ".1%"), "mentions": ("Упоминаний", "SUM(n_mentions)", ",d")}),
    "agg_complaint_rating": dict(schema="mart", cols={
        "complaints": "Жалоб в отзыве", "complaints_order": "Порядок", "platform_family": "Платформа", "product_type": "Тип товара"},
        metrics={"avg_rating": ("Средняя оценка", "SUM(sum_rating)::float / NULLIF(SUM(n_reviews), 0)", ".2f"),
                 "share_low": ("Доля оценок 1–2★", "SUM(n_low)::float / NULLIF(SUM(n_reviews), 0)", ".1%"),
                 "reviews": ("Отзывов", "SUM(n_reviews)", ",d")}),
    "product_monthly": dict(schema="mart", dttm="month", cols={
        "month": "Месяц", "title": "Товар", "platform_family": "Платформа", "product_type": "Тип товара"},
        metrics={
            "reviews": ("Отзывов", "SUM(n_reviews)", ",d"),
            "avg_rating": ("Средняя оценка", "SUM(sum_rating)::float / NULLIF(SUM(n_reviews), 0)", ".2f"),
            "share_complaint": ("Доля отзывов с жалобами", "SUM(n_complaint)::float / NULLIF(SUM(n_predicted), 0)", ".1%"),
        }),
    "product_aspect": dict(schema="mart", cols={
        "title": "Товар", "platform_family": "Платформа", "product_type": "Тип товара", "aspect_ru": "Аспект",
        "aspect_group": "Группа аспектов", "polarity_ru": "Тональность"},
        metrics={"product_share": ("Этот товар", "SUM(n_mentions)::float / NULLIF(SUM(n_predicted), 0)", ".1%"),
                 "type_share": ("Среднее по типу товара", "AVG(type_share)", ".1%")}),
    "product_aspect_monthly": dict(schema="mart", dttm="month", cols={
        "month": "Месяц", "title": "Товар", "platform_family": "Платформа", "product_type": "Тип товара",
        "aspect_ru": "Аспект", "polarity_ru": "Тональность"},
        metrics={"mentions": ("Упоминаний", "SUM(n_mentions)", ",d")}),
    "review_examples": dict(schema="mart", cols={
        "title": "Товар", "platform_family": "Платформа", "product_type": "Тип товара", "aspect_ru": "Аспект",
        "polarity_ru": "Тональность", "prob": "Уверенность модели", "rating": "Оценка", "month": "Месяц",
        "review_title": "Заголовок отзыва", "review_text": "Текст отзыва"}, metrics={}),
    "product_segments": dict(schema="mart", cols={
        "title": "Товар", "platform_family": "Платформа", "product_type": "Тип товара", "cluster_name": "Сегмент",
        "factor_1": "Фактор 1", "factor_2": "Фактор 2", "factor_3": "Фактор 3"},
        metrics={"f1": ("Фактор 1", "AVG(factor_1)", ".2f"), "f2": ("Фактор 2", "AVG(factor_2)", ".2f"),
                 "size": ("Отзывов", "MAX(n_reviews)", ",d"), "products": ("Товаров", "COUNT(*)", ",d"),
                 "avg_rating": ("Средняя оценка", "AVG(avg_rating)", ".2f")}),
    "segment_factors": dict(schema="analysis", cols={"factor": "Фактор", "aspect": "Аспект"},
        metrics={"loading": ("Нагрузка", "AVG(loading)", ".2f")}),
    "discriminant": dict(schema="analysis", cols={"aspect": "Аспект", "polarity": "Тональность"},
        metrics={"coef": ("Коэффициент LDA", "AVG(coefficient)", ".2f")}),
    "model_eval": dict(schema="mart", cols={
        "method": "Метод (полное название)", "method_short": "Метод", "aspect_ru": "Аспект", "polarity_ru": "Тональность",
        "aspect": "aspect", "evaluated_on": "Выборка"},
        metrics={"f1": ("F1", "AVG(f1)", ".3f"), "precision": ("Точность", "AVG(precision)", ".3f"),
                 "recall": ("Полнота", "AVG(recall)", ".3f"), "support": ("Примеров", "SUM(support)", ",d")}),
    "method_cost": dict(schema="ml", cols={
        "method": "Метод", "kind": "Тип", "tokens_per_review": "Токенов на отзыв",
        "weighted_per_review": "Взвеш. токенов на отзыв", "seconds_per_call": "Секунд на запрос (10 отзывов)",
        "reviews_per_second_gpu": "Отзывов в секунду (GPU)"}, metrics={}),
    "contradictions": dict(schema="mart", cols={
        "kind": "Тип противоречия", "title": "Товар", "platform_family": "Платформа",
        "product_type": "Тип товара", "rating": "Оценка", "month": "Месяц", "review_title": "Заголовок",
        "review_text": "Текст отзыва"},
        metrics={"reviews": ("Отзывов", "COUNT(*)", ",d")}),
    "layer_stats": dict(schema="mart", cols={"layer": "Слой", "object": "Объект", "step": "Шаг"},
        metrics={"rows": ("Строк", "MAX(n_rows)", ",d")}),
    "dbt_results": dict(schema="meta", cols={"node": "Узел", "resource_type": "Тип", "status": "Статус", "message": "Сообщение"},
        metrics={"count": ("Количество", "COUNT(*)", ",d"), "seconds": ("Секунд", "SUM(seconds)", ".1f")}),
    "storage_sizes": dict(schema="meta", cols={"layer": "Слой", "object": "Таблица"},
        metrics={"table_mb": ("Данные, МБ", "SUM(table_bytes) / 1048576.0", ",.0f"),
                 "index_mb": ("Индексы, МБ", "SUM(index_bytes) / 1048576.0", ",.0f"),
                 "rows": ("Строк", "SUM(rows)", ",d")}),
    "benchmarks": dict(schema="meta", cols={"experiment": "Эксперимент", "variant": "Вариант", "engine": "Движок", "query": "Запрос"},
        metrics={"seconds": ("Время, с", "AVG(seconds)", ".3f")}),
    "load_timings": dict(schema="meta", sql="""
        select case key when 'seconds_curated_reviews' then 'Отзывы: разбор, дедупликация, Parquet'
                        when 'seconds_curated_products_ratings' then 'Карточки и оценки: Parquet'
                        when 'seconds_staging_reviews' then 'Отзывы: загрузка в staging (JSONB)'
                        when 'seconds_staging_products_ratings' then 'Карточки и оценки: загрузка в staging'
                        else key end as stage, value::float as seconds
        from (select profile from meta.load_log where job = 'spark_lake' order by loaded_at desc limit 1) l,
             jsonb_each_text(l.profile) where key like 'seconds_%' and key <> 'seconds_total'""",
        cols={"stage": "Этап"}, metrics={"seconds": ("Время, с", "SUM(seconds)", ".0f")}),
    # Таблица predictions без имени схемы (схема задана в schema=): SQL-парсер Superset 6.1 читает «stream.» и даже
    # «"stream".» как ключевое слово STREAM.
    "stream_minutes": dict(schema="stream", dttm="minute", sql="""
        select date_trunc('minute', processed_at) as minute, kafka_partition, count(*) as n,
               avg(extract(epoch from processed_at - produced_at)) as latency,
               count(*) filter (where cardinality(neg_set) > 0) as n_complaint
        from predictions group by 1, 2""",
        cols={"minute": "Минута", "kafka_partition": "Партиция Kafka"},
        metrics={"processed": ("Обработано отзывов", "SUM(n)", ",d"),
                 "latency": ("Задержка, с", "AVG(latency)", ".2f"),
                 "share_complaint": ("Доля с жалобами", "SUM(n_complaint)::float / NULLIF(SUM(n), 0)", ".1%")}),
    "stream_latest": dict(schema="stream", sql="""
        select s.processed_at, s.kafka_partition, s.kafka_offset, s.rating, d.title,
               coalesce((select string_agg(a.aspect_ru, ', ' order by a.aspect_id) from core.dim_aspect a
                         where a.aspect_id = any(s.neg_set)), '') as complaints,
               coalesce((select string_agg(a.aspect_ru, ', ' order by a.aspect_id) from core.dim_aspect a
                         where a.aspect_id = any(s.pos_set)), '') as praise
        from predictions s left join mart.dim_product d on d.parent_asin = s.parent_asin""",
        cols={"processed_at": "Обработан", "kafka_partition": "Партиция", "kafka_offset": "Смещение",
              "rating": "Оценка", "title": "Товар", "complaints": "Жалобы", "praise": "Похвала"},
        metrics={"count": ("Отзывов", "COUNT(*)", ",d")}),
}


# ---------- функции для описания графиков ----------
def f_eq(col, value):
    return {"clause": "WHERE", "subject": col, "operator": "==", "comparator": value, "expressionType": "SIMPLE"}


def f_sql(sql):
    return {"clause": "WHERE", "sqlExpression": sql, "expressionType": "SQL"}


def f_time(col, rng="No filter"):
    return {"clause": "WHERE", "subject": col, "operator": "TEMPORAL_RANGE", "comparator": rng, "expressionType": "SIMPLE"}


NEG = f_eq("polarity_ru", "Недовольство")
SINCE_2010 = "2010-01-01 : 2023-10-01"


def big(ds, metric, subheader="", filters=()):
    return dict(ds=ds, viz="big_number_total", params={
        "metric": metric, "adhoc_filters": list(filters), "subheader": subheader,
        "header_font_size": 0.3, "subheader_font_size": 0.125, "y_axis_format": "SMART_NUMBER"})


def line(ds, metrics, groupby=(), filters=(), fmt="SMART_NUMBER", viz="echarts_timeseries_line", x="month",
         limit=0, stack=None, y_title="", truncate=False):
    p = {"x_axis": x, "time_grain_sqla": "P1M", "x_axis_sort_asc": True, "metrics": list(metrics),
         "groupby": list(groupby), "adhoc_filters": [f_time(x, SINCE_2010), *filters], "row_limit": 50000,
         "show_legend": True, "legendType": "scroll", "legendOrientation": "top", "rich_tooltip": True,
         "y_axis_format": fmt, "truncateYAxis": truncate, "markerEnabled": False, "zoomable": False,
         "y_axis_title": y_title, "y_axis_title_margin": 40, "y_axis_title_position": "Left"}
    if limit:
        p.update({"series_limit": limit, "series_limit_metric": metrics[0]})
    if stack:
        p["stack"] = stack
    return dict(ds=ds, viz=viz, params=p)


def bar(ds, x, metrics, groupby=(), filters=(), fmt="SMART_NUMBER", horizontal=False, sort_by_value=True, stack=False,
        x_title="", y_title=""):
    p = {"x_axis": x, "metrics": list(metrics), "groupby": list(groupby), "adhoc_filters": list(filters),
         "row_limit": 10000, "orientation": "horizontal" if horizontal else "vertical", "show_legend": bool(groupby),
         "legendType": "scroll", "legendOrientation": "top", "y_axis_format": fmt, "show_value": not groupby,
         "rich_tooltip": True, "truncateYAxis": False, "x_axis_title": x_title, "y_axis_title": y_title,
         "x_axis_title_margin": 30, "y_axis_title_margin": 50, "y_axis_title_position": "Left"}
    if sort_by_value:
        p.update({"x_axis_sort": metrics[0] if isinstance(metrics[0], str) else metrics[0]["label"],
                  "x_axis_sort_asc": horizontal})
    else:
        p.update({"x_axis_sort_asc": True})
    if stack:
        p["stack"] = "Stack"
    return dict(ds=ds, viz="echarts_timeseries_bar", params=p)


def heat(ds, x, y, metric, filters=(), fmt=".1%", normalize="heatmap"):
    return dict(ds=ds, viz="heatmap_v2", params={
        "x_axis": x, "groupby": [y], "metric": metric, "adhoc_filters": list(filters), "row_limit": 10000,
        "normalize_across": normalize, "linear_color_scheme": "superset_seq_1", "show_values": True,
        "show_legend": False, "legend_type": "continuous", "y_axis_format": fmt, "sort_x_axis": "alpha_asc",
        "sort_y_axis": "alpha_asc", "xscale_interval": -1, "yscale_interval": -1, "left_margin": "auto",
        "bottom_margin": "auto", "value_bounds": [None, None]})


def table(ds, columns, order=None, filters=(), limit=200, page=10):
    p = {"query_mode": "raw", "all_columns": list(columns), "adhoc_filters": list(filters), "row_limit": limit,
         "server_page_length": page, "include_search": True, "table_timestamp_format": "%Y-%m",
         "allow_render_html": False, "show_cell_bars": False}
    if order:
        p["order_by_cols"] = [f'["{order[0]}", {str(order[1]).lower()}]']
    return dict(ds=ds, viz="table", params=p)


def agg_table(ds, groupby, metrics, filters=(), order_metric=None, limit=100):
    return dict(ds=ds, viz="table", params={
        "query_mode": "aggregate", "groupby": list(groupby), "metrics": list(metrics), "adhoc_filters": list(filters),
        "row_limit": limit, "server_page_length": 20, "include_search": False, "order_desc": True,
        "timeseries_limit_metric": order_metric or metrics[0], "show_cell_bars": True, "table_timestamp_format": "%Y-%m"})


def pie(ds, groupby, metric, filters=()):
    return dict(ds=ds, viz="pie", params={
        "groupby": [groupby], "metric": metric, "adhoc_filters": list(filters), "row_limit": 100, "donut": True,
        "show_labels": True, "label_type": "key_value", "show_legend": True, "legendOrientation": "right",
        "number_format": "SMART_NUMBER", "innerRadius": 40, "outerRadius": 75})


def bubble(ds, entity, x, y, size, series):
    return dict(ds=ds, viz="bubble_v2", params={
        "entity": entity, "x": x, "y": y, "size": size, "series": series, "adhoc_filters": [], "row_limit": 3000,
        "max_bubble_size": "15", "show_legend": True, "legendType": "scroll", "legendOrientation": "top",
        "x_axis_label": "Фактор 1", "y_axis_label": "Фактор 2", "opacity": 0.6, "xAxisFormat": ".1f", "y_axis_format": ".1f",
        "x_axis_title_margin": 30, "y_axis_title_margin": 30, "tooltipSizeFormat": ",d"})


def md(text, width=12, height=14):
    return dict(markdown=text.strip(), width=width, height=height)


# ---------- графики: ключ -> описание и заголовок ----------
CHARTS = {
    # Обзор
    "kpi_reviews": ("Отзывов", big("agg_monthly", "reviews", "отзывов о видеоиграх и оборудовании")),
    "kpi_products": ("Товаров", big("dim_product", "products", "игр, консолей и аксессуаров", [f_sql("n_reviews > 0")])),
    "kpi_rating": ("Средняя оценка", big("agg_monthly", "avg_rating", "звёзд из 5")),
    "kpi_low": ("Оценки 1–2★", big("agg_monthly", "share_low", "доля низких оценок")),
    "kpi_complaint": ("Отзывы с жалобами", big("agg_monthly", "share_complaint", "доля отзывов, где модель нашла жалобу")),
    "reviews_by_platform": ("Отзывы по месяцам и платформам",
                            line("agg_monthly", ["reviews"], ["platform_family"], viz="echarts_area", stack="Stack",
                                 y_title="Отзывов в месяц")),
    "rating_trend": ("Средняя оценка по месяцам",
                     line("agg_monthly", ["avg_rating"], fmt=".2f", y_title="Средняя оценка", truncate=True)),
    "complaint_trend": ("Доля отзывов с жалобами по месяцам",
                        line("agg_monthly", ["share_complaint", "share_low"], fmt=".0%", y_title="Доля отзывов")),
    "top_complaints": ("Главные причины недовольства",
                       bar("agg_aspect_monthly", "aspect_ru", ["share"], filters=[NEG], fmt=".1%", horizontal=True)),
    "rating_by_platform": ("Распределение оценок по платформам",
                           bar("agg_rating", "platform_family", ["reviews"], ["rating"], stack=True, sort_by_value=False, horizontal=True)),
    # Причины
    "aspect_trend": ("Динамика причин недовольства (доля отзывов)",
                     line("agg_aspect_monthly", ["share"], ["aspect_ru"], filters=[NEG], fmt=".1%", limit=8,
                          y_title="Доля отзывов с жалобой")),
    "aspect_platform": ("Причины недовольства по платформам",
                        heat("agg_aspect_monthly", "platform_family", "aspect_ru", "share", [NEG])),
    "aspect_type": ("Причины недовольства по типам товаров",
                    heat("agg_aspect_monthly", "product_type", "aspect_ru", "share", [NEG], normalize="x")),
    "aspect_rating": ("Жалобы по оценкам: модель не видит звёзд, но жалобы сосредоточены в низких оценках",
                      heat("agg_aspect_rating", "rating", "aspect_ru", "share", [NEG], normalize="y")),
    "praise_vs_complaints": ("Похвала и недовольство по аспектам",
                             bar("agg_aspect_monthly", "aspect_ru", ["share"], ["polarity_ru"], fmt=".1%", horizontal=True)),
    # Товар
    "product_reviews": ("Отзывов о товаре", big("product_monthly", "reviews")),
    "product_rating": ("Средняя оценка товара", big("product_monthly", "avg_rating")),
    "product_complaint": ("Доля отзывов с жалобами", big("product_monthly", "share_complaint")),
    "product_trend": ("Отзывы и оценка товара по месяцам",
                      line("product_monthly", ["reviews"], viz="echarts_timeseries_bar", y_title="Отзывов")),
    "product_rating_trend": ("Средняя оценка товара по месяцам",
                             line("product_monthly", ["avg_rating"], fmt=".2f", y_title="Средняя оценка", truncate=True)),
    "product_profile": ("Профиль недовольства: товар против среднего по его типу",
                        bar("product_aspect", "aspect_ru", ["product_share", "type_share"], filters=[NEG], fmt=".1%",
                            horizontal=True)),
    "product_aspect_trend": ("Жалобы на товар по месяцам",
                             line("product_aspect_monthly", ["mentions"], ["aspect_ru"], filters=[NEG],
                                  viz="echarts_timeseries_bar", stack="Stack", limit=6, y_title="Отзывов с жалобой")),
    "product_examples": ("Примеры отзывов по причинам (наиболее уверенные ответы модели)",
                         table("review_examples", ["aspect_ru", "polarity_ru", "prob", "rating", "month",
                                                   "review_title", "review_text"], order=("prob", False), limit=500)),
    # Сегменты
    "segments_map": ("Товары в пространстве факторов, цвет — сегмент (k-средних)",
                     bubble("product_segments", "title", "f1", "f2", "size", "cluster_name")),
    "segment_profile": ("Сегменты товаров", agg_table("product_segments", ["cluster_name"], ["products", "avg_rating", "size"])),
    "factor_loadings": ("Факторные нагрузки аспектов", heat("segment_factors", "factor", "aspect", "loading", fmt=".2f",
                                                           normalize="heatmap")),
    "lda": ("Дискриминантный анализ: что отличает игры с низкой оценкой",
            bar("discriminant", "aspect", ["coef"], ["polarity"], fmt=".2f", horizontal=True)),
    # Качество модели
    "eval_macro": ("Качество методов на контрольной выборке (macro-F1 по аспектам)",
                   bar("model_eval", "method_short", ["f1"], filters=[f_eq("aspect", "__macro__"), f_eq("polarity", "both")],
                       fmt=".3f", horizontal=True)),
    "eval_aspects": ("F1 по аспектам (недовольство)",
                     heat("model_eval", "method_short", "aspect_ru", "f1", [f_eq("polarity", "neg"), f_sql("aspect <> '__macro__'")],
                          fmt=".2f", normalize="heatmap")),
    "eval_table": ("Точность и полнота методов",
                   agg_table("model_eval", ["method_short", "polarity_ru"], ["f1", "precision", "recall"],
                             [f_eq("aspect", "__macro__")], order_metric="f1")),
    "cost_table": ("Стоимость и скорость методов разметки", table("method_cost", [
        "method", "kind", "tokens_per_review", "weighted_per_review", "seconds_per_call", "reviews_per_second_gpu"],
        limit=50, page=12)),
    "stars_check": ("Независимая проверка: средняя оценка по числу найденных жалоб",
                    bar("agg_complaint_rating", "complaints", ["avg_rating"], fmt=".2f", sort_by_value=False,
                        x_title="Жалоб, найденных моделью в тексте", y_title="Средняя оценка, ★")),
    # Данные и хранилище
    "layers": ("Строк на каждом слое", bar("layer_stats", "layer", ["rows"], sort_by_value=False, horizontal=True)),
    "dbt_status": ("Тесты dbt", pie("dbt_results", "status", "count", [f_eq("resource_type", "test")])),
    "dbt_table": ("Результаты тестов dbt", table("dbt_results", ["node", "status", "failures", "seconds"],
                                                 filters=[f_eq("resource_type", "test")], limit=300, page=12)),
    "contradiction_counts": ("Противоречия текста и оценки", pie("contradictions", "kind", "reviews")),
    "contradiction_examples": ("Отзывы, текст которых противоречит оценке",
                               table("contradictions", ["kind", "rating", "title", "review_title", "review_text"],
                                     limit=300, page=8)),
    "storage": ("Объём таблиц хранилища, МБ",
                bar("storage_sizes", "object", ["table_mb", "index_mb"], stack=True, horizontal=True, fmt=",.0f",
                    filters=[f_sql("table_bytes > 100 * 1024 * 1024")])),
    "benchmarks": ("Сравнение вариантов хранения: время запроса, с",
                   bar("benchmarks", "query", ["seconds"], ["engine"], fmt=".2f", horizontal=True, sort_by_value=False)),
    "load_timings": ("Время этапов загрузки (Spark), с", bar("load_timings", "stage", ["seconds"], fmt=".0f", horizontal=True)),
    # Поток
    "stream_total": ("Обработано из Kafka", big("stream_latest", "count", "отзывов классифицировано потоком")),
    "stream_rate": ("Отзывов в минуту по партициям Kafka",
                    line("stream_minutes", ["processed"], ["kafka_partition"], x="minute", viz="echarts_timeseries_bar",
                         stack="Stack", y_title="Отзывов в минуту")),
    "stream_latency": ("Средняя задержка обработки, с", big("stream_minutes", "latency", "от отправки в Kafka до записи в хранилище")),
    "stream_complaints": ("Доля отзывов с жалобами в потоке", big("stream_minutes", "share_complaint", "по ответам модели DistilBERT")),
    "stream_table": ("Последние обработанные отзывы", table("stream_latest", [
        "processed_at", "kafka_partition", "kafka_offset", "rating", "title", "complaints", "praise"],
        order=("processed_at", False), limit=100, page=10)),
}
# поминутная детализация для графиков потока
for k in ("stream_rate",):
    CHARTS[k][1]["params"].update({"time_grain_sqla": "PT1M", "adhoc_filters": [f_time("minute", "No filter")]})

# ---------- размещение: вкладки -> ряды -> (ключ графика, ширина 1..12, высота) или текстовый блок ----------
TABS = [
    ("Обзор", [
        [md("""
### Почему у игры такая оценка
Хранилище **4,6 млн отзывов** Amazon о видеоиграх, консолях и аксессуарах (1998–2023). Нейросеть прочитала каждый
отзыв и отметила, какие свойства товара покупатель хвалит или ругает (16 аспектов). Фильтры сверху действуют на все
вкладки: платформа, тип товара, период.""", 12, 16)],
        [("kpi_reviews", 3, 18), ("kpi_products", 2, 18), ("kpi_rating", 2, 18), ("kpi_low", 2, 18), ("kpi_complaint", 3, 18)],
        [("reviews_by_platform", 8, 50), ("top_complaints", 4, 50)],
        [("complaint_trend", 6, 45), ("rating_trend", 6, 45)],
        [("rating_by_platform", 12, 55)],
    ]),
    ("Причины недовольства", [
        [("aspect_trend", 12, 55)],
        [("aspect_platform", 6, 85), ("aspect_type", 6, 85)],
        [("aspect_rating", 6, 85), ("praise_vs_complaints", 6, 85)],
    ]),
    ("Товар", [
        [md("""Выберите товар в фильтре **«Товар»** слева (доступны товары с 30 и более отзывами). Профиль показывает,
на что покупатели этого товара жалуются чаще или реже, чем в среднем по его типу.""", 12, 10)],
        [("product_reviews", 4, 20), ("product_rating", 4, 20), ("product_complaint", 4, 20)],
        [("product_trend", 6, 45), ("product_rating_trend", 6, 45)],
        [("product_profile", 6, 60), ("product_aspect_trend", 6, 60)],
        [("product_examples", 12, 70)],
    ]),
    ("Сегменты игр", [
        [md("""Товары с 50 и более отзывами описаны долями жалоб и похвалы по 16 аспектам. **Факторный анализ** сводит их к
трём скрытым факторам, **кластерный анализ** (k-средних) делит товары на сегменты, **дискриминантный анализ**
показывает, какие аспекты сильнее всего отличают товары со средней оценкой ниже 3,5.""", 12, 12)],
        [("segments_map", 8, 70), ("segment_profile", 4, 70)],
        [("factor_loadings", 6, 70), ("lda", 6, 70)],
    ]),
    ("Качество модели", [
        [md("""Все методы сравниваются с эталонной разметкой контрольной выборки (отзывы 2022–2023 гг., поровну на каждую
оценку): её независимо разметили три сильные языковые модели разных разработчиков, эталон — решение большинства. Ученическая модель обучена на разметке других, более дешёвых моделей.""", 12, 12)],
        [("eval_macro", 6, 55), ("stars_check", 6, 55)],
        [("eval_aspects", 7, 90), ("eval_table", 5, 90)],
        [("cost_table", 12, 60)],
    ]),
    ("Данные и хранилище", [
        [("layers", 6, 45), ("load_timings", 6, 45)],
        [("dbt_status", 4, 55), ("dbt_table", 8, 55)],
        [("contradiction_counts", 4, 60), ("contradiction_examples", 8, 60)],
        [("storage", 6, 80), ("benchmarks", 6, 80)],
    ]),
]

STREAM_TABS = [
    ("Поток", [
        [md("""Новые отзывы поступают в топик Kafka `reviews.raw` (3 партиции), потребитель классифицирует их
ученической моделью (ONNX, CPU) и записывает в `stream.predictions`. Дашборд обновляется каждые 10 секунд.""", 12, 10)],
        [("stream_total", 4, 20), ("stream_latency", 4, 20), ("stream_complaints", 4, 20)],
        [("stream_rate", 12, 45)],
        [("stream_table", 12, 60)],
    ]),
]

# ---------- фильтры дашборда ----------
FILTERS = [
    dict(name="Платформа", ds="agg_monthly", column="platform_family", multi=True),
    dict(name="Тип товара", ds="agg_monthly", column="product_type", multi=True),
    dict(name="Период", type="filter_time", column="month"),
    dict(name="Товар", ds="product_aspect", column="title", multi=False, tab="Товар", default="Cyberpunk 2077"),
]
