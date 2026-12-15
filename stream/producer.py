"""Продюсер Kafka: отправляет отзывы из хранилища в топик reviews.raw так, будто они поступают сейчас.

Отзывы 2023 года (последние месяцы данных, в обучении не участвовали) отправляются в хронологическом порядке с
ключом — идентификатором товара и с заданной скоростью. Запуск: python -m stream.producer [--rate 40] [--limit 20000]
"""

import argparse
import json
import os
import time

import psycopg
from confluent_kafka import Producer
from confluent_kafka.admin import AdminClient, NewTopic

TOPIC = "reviews.raw"
SQL = """
select h.review_hk, h.parent_asin, s.rating, s.reviewed_at, s.title, s.text, p.title as product,
       case when p.categories ? 'Accessories' then 'accessory' when p.categories ? 'Consoles' then 'console'
            when p.categories ? 'Games' or p.categories ? 'Downloadable Content' then 'game'
            when p.categories is null then 'unknown' else 'other' end as product_type
from core.hub_review h join core.sat_review s using (review_hk)
left join core.sat_product p on p.product_hk = md5(h.parent_asin)
where s.reviewed_at >= '2023-01-01' order by s.reviewed_at limit %s
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rate", type=float, default=40, help="отзывов в секунду")
    ap.add_argument("--limit", type=int, default=20000)
    a = ap.parse_args()
    servers = os.environ.get("KAFKA", "kafka:9092")
    admin = AdminClient({"bootstrap.servers": servers})
    if TOPIC not in admin.list_topics(timeout=30).topics:
        admin.create_topics([NewTopic(TOPIC, num_partitions=3, replication_factor=1)])[TOPIC].result()
        print(f"topic {TOPIC} created with 3 partitions")
    producer = Producer({"bootstrap.servers": servers, "linger.ms": 20, "acks": "all"})
    with psycopg.connect() as con:
        rows = con.execute(SQL, (a.limit,)).fetchall()
    cols = ["review_id", "parent_asin", "rating", "reviewed_at", "title", "text", "product", "product_type"]
    started = time.time()
    for n, row in enumerate(rows, 1):
        msg = dict(zip(cols, row))
        msg["reviewed_at"] = msg["reviewed_at"].isoformat()
        msg["produced_at"] = time.time()
        producer.produce(TOPIC, key=msg["parent_asin"], value=json.dumps(msg, ensure_ascii=False))
        producer.poll(0)
        delay = started + n / a.rate - time.time()
        if delay > 0:
            time.sleep(delay)
        if n % 1000 == 0:
            print(f"{n} sent", flush=True)
    producer.flush()
    print(f"{len(rows)} reviews sent in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()
