#!/bin/sh
# Всё между разметкой языковыми моделями и хранилищем, по порядку: цели обучения, ученики, базовые методы, оценка,
# предсказания по всему корпусу и модель ONNX для потребителя Kafka.
# Нужны установленные зависимости (python в PATH — из виртуального окружения); где идёт обучение, решает ml/train.sh.
set -e
cd "$(dirname "$0")/.."
python -m ml.prepare
# Основная модель и сравнение, на которое она отвечает: мягкие метки трёх учителей или жёсткие метки одного, на одних
# и тех же отзывах, по три начальных значения генератора, потому что разброс одного запуска сопоставим с разницей.
for seed in 13 14 15; do
  suffix=$([ "$seed" = 13 ] || echo "-s$seed")
  ml/train.sh fit --base answerdotai/ModernBERT-base --target soft --name "modernbert-soft$suffix" --epochs 6 --lr 8e-5 --seed "$seed"
  ml/train.sh fit --base answerdotai/ModernBERT-base --target hard --name "modernbert-hard$suffix" --epochs 6 --lr 8e-5 --seed "$seed"
done
# Компактный ученик для потока на CPU.
ml/train.sh fit --base distilbert-base-uncased --target soft --name distilbert-soft --epochs 4 --lr 5e-5
python -m ml.baselines
python -m ml.evaluate
python -m ml.export_corpus
ml/train.sh infer --name modernbert-soft
ml/train.sh embed --name modernbert-soft --corpus emb_sample.parquet
python -m ml.export_onnx distilbert-soft
