#!/bin/sh
# Копия зоны curated (Parquet) из HDFS, чтобы DuckDB читал те же файлы (запуск в контейнере namenode).
set -e
rm -rf /data/work/lake && mkdir -p /data/work/lake
hdfs dfs -get /lake/curated /data/work/lake/
du -sh /data/work/lake/curated/*
