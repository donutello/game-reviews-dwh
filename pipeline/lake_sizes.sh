#!/bin/sh
# Объёмы зон озера в meta.storage_sizes (запуск на машине со стеком compose).
COMPOSE=${COMPOSE:-podman-compose}
$COMPOSE exec -T namenode hdfs dfs -du -s /lake/raw/amazon-videogames-reviews.jsonl.gz /lake/raw/amazon-videogames-meta.jsonl.gz \
  /lake/curated/reviews /lake/curated/products /lake/curated/ratings 2>/dev/null |
awk '{zone = ($3 ~ /raw/) ? "HDFS raw" : "HDFS curated"; sub("/lake/", "", $3);
      printf "insert into meta.storage_sizes values (now(), %c%s%c, %c%s%c, null, %s, 0);\n", 39, zone, 39, 39, $3, 39, $1}' |
$COMPOSE exec -T postgres psql -U postgres -d warehouse -q -c "delete from meta.storage_sizes where layer like 'HDFS%'" -f -
