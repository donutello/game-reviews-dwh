#!/bin/sh
# Загрузка результатов модели в хранилище и обновление всего, что от них зависит.
#   pipeline/load_ml.sh <основной запуск> [другие запуски...]
# Ожидает data/work/{labels,eval,runs/<запуск>} рядом с кодом.
set -e
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-podman-compose}
job() { $COMPOSE --profile jobs run --rm --no-deps "$@"; }
prod=$1; shift
job tools python -m ml.load_predictions labels
job tools python -m ml.load_predictions run "$prod" --production
for run in "$@"; do job tools python -m ml.load_predictions run "$run"; done
job tools python -m ml.load_predictions eval
if [ -f "data/work/runs/$prod/embeddings.parquet" ]; then
  job tools python -m ml.load_predictions embeddings "$prod"
  job tools python -m analysis.benchmarks vector
fi
sh pipeline/run_all.sh dbt stats
sh pipeline/lake_sizes.sh
job tools python -m dashboard.build
