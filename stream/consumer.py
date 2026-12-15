"""Потребитель Kafka: классифицирует каждый новый отзыв моделью-учеником (ONNX, CPU) и сохраняет результат.

Группа потребителей "classifier", топик reviews.raw. Сообщения читаются небольшими пакетами; смещения фиксируются
только после записи пакета в stream.predictions, поэтому при сбое пакет читается заново, а не теряется
(доставка «хотя бы один раз»). Запуск: python -m stream.consumer
"""

import json
import os
from datetime import datetime, timezone

import numpy as np
import psycopg
from confluent_kafka import Consumer

from stream.model import OnnxStudent

TOPIC, BATCH = "reviews.raw", 32


def main():
    model = OnnxStudent("ml/onnx")
    consumer = Consumer({"bootstrap.servers": os.environ.get("KAFKA", "kafka:9092"), "group.id": "classifier",
                         "auto.offset.reset": "earliest", "enable.auto.commit": False})
    consumer.subscribe([TOPIC])
    with psycopg.connect(autocommit=True) as con:
        print("consumer started", flush=True)
        while True:
            msgs = [m for m in consumer.consume(num_messages=BATCH, timeout=2.0) if m and not m.error()]
            if not msgs:
                continue
            reviews = [json.loads(m.value()) for m in msgs]
            probs = model.predict([r for r in reviews])
            labels = probs.argmax(-1)  # отзыв x аспект: 0 — нет, 1 — жалоба, 2 — похвала
            rows = []
            for m, r, lab in zip(msgs, reviews, labels):
                rows.append((r["review_id"], r["parent_asin"], r["rating"], r["reviewed_at"],
                             [int(i) + 1 for i in np.where(lab == 1)[0]], [int(i) + 1 for i in np.where(lab == 2)[0]],
                             m.partition(), m.offset(), datetime.fromtimestamp(r["produced_at"], timezone.utc)))
            with con.cursor() as cur:
                cur.executemany("insert into stream.predictions (review_id, parent_asin, rating, reviewed_at, neg_set, "
                                "pos_set, kafka_partition, kafka_offset, produced_at) values (%s,%s,%s,%s,%s,%s,%s,%s,%s)", rows)
            consumer.commit(asynchronous=False)


if __name__ == "__main__":
    main()
