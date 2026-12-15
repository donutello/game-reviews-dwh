"""Spark SQL над зоной curated озера (Parquet): те же запросы, что в analysis/benchmarks.py.

Также записывает объём каждой зоны озера. Результаты пишутся в meta.benchmarks и meta.storage_sizes.
Запуск в контейнере spark: spark-submit ... /opt/pipeline/spark_bench.py
"""

import os
import statistics
import time

from pyspark.sql import SparkSession

HDFS = "hdfs://namenode:8020/lake"
JDBC = "jdbc:postgresql://postgres:5432/warehouse?stringtype=unspecified"
PG = {"user": "postgres", "password": os.environ["PGPASSWORD"], "driver": "org.postgresql.Driver"}
QUERIES = {
    "Отзывов и средняя оценка по годам": "select year, count(*), avg(rating) from reviews group by year order by year",
    "Топ-10 товаров по числу отзывов": "select parent_asin, count(*) n from reviews group by parent_asin order by n desc limit 10",
    "Доля низких оценок у подтверждённых покупок": "select verified_purchase, avg(cast(rating <= 2 as int)) from reviews group by verified_purchase",
    "Средняя длина текста по оценкам": "select rating, avg(length(text)) from reviews group by rating order by rating",
}

spark = SparkSession.builder.appName("reviews-bench").getOrCreate()
spark.sparkContext.setLogLevel("WARN")
spark.read.parquet(f"{HDFS}/curated/reviews").createOrReplaceTempView("reviews")
rows = []
for name, sql in QUERIES.items():
    spark.sql(sql).collect()  # прогревочный запуск
    times = []
    for _ in range(3):
        t = time.perf_counter()
        n = len(spark.sql(sql).collect())
        times.append(time.perf_counter() - t)
    rows.append((time.strftime("%Y-%m-%d %H:%M:%S"), "engines", "", "Spark SQL (HDFS Parquet)", name, statistics.median(times), n, ""))
    print(name, statistics.median(times), flush=True)
spark.createDataFrame(rows, "run_at string, experiment string, variant string, engine string, query string, seconds double, rows long, note string") \
    .write.mode("append").jdbc(JDBC, "meta.benchmarks", properties=PG)

path = spark._jvm.org.apache.hadoop.fs.Path
fs = path(HDFS).getFileSystem(spark._jsc.hadoopConfiguration())
sizes = []
for zone, obj in [("HDFS raw", "raw/amazon-videogames-reviews.jsonl.gz"), ("HDFS raw", "raw/amazon-videogames-meta.jsonl.gz"),
                  ("HDFS curated", "curated/reviews"), ("HDFS curated", "curated/products"), ("HDFS curated", "curated/ratings")]:
    size = fs.getContentSummary(path(f"{HDFS}/{obj}")).getLength()
    sizes.append((time.strftime("%Y-%m-%d %H:%M:%S"), zone, obj, None, size, 0))
spark.createDataFrame(sizes, "measured_at string, layer string, object string, rows long, table_bytes long, index_bytes long") \
    .write.mode("append").jdbc(JDBC, "meta.storage_sizes", properties=PG)
spark.stop()
