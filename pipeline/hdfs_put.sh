#!/bin/sh
# Зона raw озера: три исходных файла копируются в HDFS без изменений.
# Запуск в контейнере namenode: compose exec namenode sh /opt/pipeline/hdfs_put.sh
set -e
hdfs dfs -mkdir -p /lake/raw /lake/curated
for f in amazon-videogames-reviews.jsonl.gz amazon-videogames-meta.jsonl.gz amazon-videogames-ratings.csv.gz; do
  hdfs dfs -put -f "/data/raw/$f" "/lake/raw/$f"
done
hdfs dfs -ls -h /lake/raw
hdfs dfs -checksum /lake/raw/*
