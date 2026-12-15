"""Задание Spark: зона raw озера HDFS -> зона curated (Parquet) -> staging в PostgreSQL.

1. Читает три исходных файла из hdfs:///lake/raw (их кладёт туда без изменений pipeline/hdfs_put.sh).
2. Зона curated: типизированные отзывы без повторов с разбиением по году; товары; оценки. Формат Parquet.
3. Staging: каждая исходная строка JSON попадает в PostgreSQL без изменений (столбец `record`, тип jsonb) через JDBC;
   CSV с оценками загружается в типизированные столбцы. Очистка выполняется позже, в dbt.
4. Профиль загрузки (число строк, повторы, пустые значения, время) пишется в meta.load_log.
"""

import json
import os
import time

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

HDFS = "hdfs://namenode:8020/lake"
JDBC = "jdbc:postgresql://postgres:5432/warehouse?stringtype=unspecified&reWriteBatchedInserts=true"
PG = {"user": "postgres", "password": os.environ["PGPASSWORD"], "driver": "org.postgresql.Driver"}

spark = SparkSession.builder.appName("reviews-lake").getOrCreate()
spark.sparkContext.setLogLevel("WARN")
profile, started = {}, time.time()


def step(name, t0):
    profile[f"seconds_{name}"] = round(time.time() - t0, 1)
    print(f"{name}: {profile[f'seconds_{name}']} s", flush=True)
    return time.time()


review_schema = T.StructType([
    T.StructField("rating", T.DoubleType()), T.StructField("title", T.StringType()),
    T.StructField("text", T.StringType()), T.StructField("images", T.ArrayType(T.MapType(T.StringType(), T.StringType()))),
    T.StructField("asin", T.StringType()), T.StructField("parent_asin", T.StringType()),
    T.StructField("user_id", T.StringType()), T.StructField("timestamp", T.LongType()),
    T.StructField("helpful_vote", T.IntegerType()), T.StructField("verified_purchase", T.BooleanType()),
])

t = time.time()
# ---------- зона curated ----------
raw_reviews = spark.read.schema(review_schema).json(f"{HDFS}/raw/amazon-videogames-reviews.jsonl.gz").repartition(32)
reviews = (raw_reviews
           .withColumn("ts", (F.col("timestamp") / 1000).cast("timestamp"))
           .withColumn("year", F.year("ts"))
           .withColumn("n_images", F.size("images")).drop("images"))
profile["raw_reviews"] = reviews.count()
w = Window.partitionBy("user_id", "parent_asin", "timestamp").orderBy(F.col("helpful_vote").desc())
curated = reviews.withColumn("rn", F.row_number().over(w)).filter("rn = 1").drop("rn")
curated.write.mode("overwrite").partitionBy("year").parquet(f"{HDFS}/curated/reviews")
curated = spark.read.parquet(f"{HDFS}/curated/reviews")
profile["curated_reviews"] = curated.count()
profile["duplicates_removed"] = profile["raw_reviews"] - profile["curated_reviews"]
profile["empty_text"] = curated.filter(F.length(F.trim(F.coalesce("text", F.lit("")))) == 0).count()
profile["reviews_by_year"] = {r["year"]: r["count"] for r in curated.groupBy("year").count().collect()}
t = step("curated_reviews", t)

product_schema = ("main_category string, title string, average_rating double, rating_number long, "
                  "features array<string>, description array<string>, price string, store string, "
                  "categories array<string>, details map<string,string>, parent_asin string, bought_together string")
products = spark.read.schema(product_schema).json(f"{HDFS}/raw/amazon-videogames-meta.jsonl.gz")
products.write.mode("overwrite").parquet(f"{HDFS}/curated/products")
profile["raw_products"] = products.count()

ratings = (spark.read.csv(f"{HDFS}/raw/amazon-videogames-ratings.csv.gz", header=True,
                          schema="user_id string, parent_asin string, rating double, timestamp long"))
ratings.write.mode("overwrite").parquet(f"{HDFS}/curated/ratings")
profile["raw_ratings"] = ratings.count()
t = step("curated_products_ratings", t)

# ---------- staging в PostgreSQL ----------
def to_staging(path, table):
    lines = spark.read.text(path).withColumnRenamed("value", "record").withColumn("source_file", F.lit(path.rsplit("/", 1)[1]))
    (lines.repartition(16).write.mode("overwrite").option("truncate", "true").option("batchsize", 5000)
     .jdbc(JDBC, table, properties=PG))


to_staging(f"{HDFS}/raw/amazon-videogames-reviews.jsonl.gz", "staging.reviews_raw")
t = step("staging_reviews", t)
to_staging(f"{HDFS}/raw/amazon-videogames-meta.jsonl.gz", "staging.products_raw")
ratings.repartition(8).write.mode("overwrite").option("truncate", "true").option("batchsize", 10000).jdbc(JDBC, "staging.ratings", properties=PG)
t = step("staging_products_ratings", t)

profile["seconds_total"] = round(time.time() - started, 1)
log = spark.createDataFrame([(time.strftime("%Y-%m-%d %H:%M:%S"), "spark_lake", json.dumps(profile))],
                            "loaded_at string, job string, profile string")
log.write.mode("append").jdbc(JDBC, "meta.load_log", properties=PG)
print(json.dumps(profile, indent=1))
with open("/opt/out/spark_profile.json", "w") as f:
    json.dump(profile, f, indent=1)
spark.stop()
