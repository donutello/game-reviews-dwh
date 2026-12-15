#!/bin/sh
# Весь пакетный конвейер по шагам, на машине, где запущен стек compose.
#   pipeline/run_all.sh [lake] [dbt] [stats] [dashboard]     (без аргументов — все шаги)
# В COMPOSE можно указать "docker compose" вместо podman-compose.
set -e
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-podman-compose}
job() { $COMPOSE --profile jobs run --rm --no-deps "$@"; }
$COMPOSE exec postgres sh -c 'until pg_isready -q -U postgres -d warehouse && psql -U postgres -d warehouse -qc "select 1" >/dev/null 2>&1; do sleep 3; done'
steps=${*:-"lake dbt stats dashboard"}
for step in $steps; do
  echo "=== $step $(date +%T)"
  case $step in
    lake)      $COMPOSE exec namenode sh /opt/pipeline/hdfs_put.sh
               job spark ;;
    dbt)       job dbt build --full-refresh || true          # ошибки записываются, но не останавливают конвейер
               job tools python pipeline/load_dbt_results.py ;;
    stats)     job tools python -m analysis.segments
               job tools python pipeline/storage_sizes.py ;;
    dashboard) job tools python -m dashboard.build ;;
  esac
done
