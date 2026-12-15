#!/bin/sh
# Запуск ml/gpu/train.py в рабочем каталоге, где лежит только то, что он читает, затем копирование запусков в data/work/runs.
#   ml/train.sh fit --base answerdotai/ModernBERT-base --target soft --name modernbert-soft
#   ml/train.sh infer --name modernbert-soft
# TRAIN_DIR — рабочий каталог (по умолчанию data/work/train-job). TRAIN_RUNNER — команда, которая выполняет в нём
# `python <аргументы>` (по умолчанию python на этой машине, нужны torch, transformers и pyarrow); чтобы обучать на
# другой машине, укажите в нём свою обёртку.
set -e
cd "$(dirname "$0")/.."
REPO=$PWD
JOB=${TRAIN_DIR:-$REPO/data/work/train-job}
mkdir -p "$JOB" data/work/runs
cp ml/gpu/train.py data/work/gpu/train.jsonl data/work/gpu/dev.jsonl data/work/gpu/control.jsonl "$JOB/"
# Корпус большой: он копируется только для шага, который его читает.
case "$1" in
  infer) cp -u data/work/gpu/corpus.parquet "$JOB/" ;;
  embed) cp -u data/work/gpu/emb_sample.parquet "$JOB/" ;;
  *) rm -f "$JOB/corpus.parquet" "$JOB/emb_sample.parquet" ;;
esac
cd "$JOB"
${TRAIN_RUNNER:-python} train.py "$@"
cd "$REPO"
for run in "$JOB"/runs/*; do
  dest=data/work/runs/$(basename "$run")
  mkdir -p "$dest"
  cp -r "$run"/metrics.json "$run"/*.jsonl "$run"/tokenizer "$dest/" 2>/dev/null || true
  for f in predictions.parquet embeddings.parquet model.pt; do
    [ -f "$run/$f" ] && cp -u "$run/$f" "$dest/"
  done
done
echo "runs copied to data/work/runs"
