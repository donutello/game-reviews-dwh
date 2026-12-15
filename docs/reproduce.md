# Пересборка работы

Здесь по порядку описано, как получить всё — от скачанных исходных файлов до готового дашборда. Для каждого шага
указано, что он читает и пишет, сколько примерно длится и как проверить результат. Команды выполняются из корня
репозитория с активным виртуальным окружением (`. .venv/bin/activate`), если в шаге не сказано «в контейнере tools».

| № | Шаг | Время | Что нужно |
|---|---|---|---|
| 1 | Инструменты и настройки | 15–30 мин | Podman или Docker, Python 3.14 |
| 2 | Исходные данные | 10 мин | 1 ГБ на диске |
| 3 | Озеро и хранилище | до часа | |
| 4 | Выборки отзывов | 5 мин | |
| 5 | Разметка языковыми моделями | около суток | сервер с API, совместимым с OpenAI, и ключ брокера |
| 6 | Модели-ученики, базовые методы, оценка | около 2,5 ч | видеокарта CUDA с 10 ГБ |
| 7 | Предсказания в хранилище | 20 мин | |
| 8 | Дашборд и поток | 10 мин | |
| 9 | Эксперименты с хранением | 30 мин | |

Шаг 5 — единственный платный и единственный, который не повторяется в точности: языковые модели каждый раз отвечают
немного по-разному. Его результаты (`data/work/labels/`) сохраняются, поэтому пересборка обычно начинается с шага 6 с
той же разметкой.

## 1. Инструменты и настройки

```sh
python3.14 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

Создайте файл `.env` рядом с `compose.yaml` (он не попадает в git):

```sh
PGPASSWORD=<любой пароль>
SUPERSET_SECRET_KEY=<длинная случайная строка>
SUPERSET_ADMIN_PASSWORD=<пароль администратора дашборда>
# VOLUMES_DIR=/big/disk/volumes     # где PostgreSQL, HDFS и Kafka хранят данные; по умолчанию ./data/volumes
```

Разметка (шаг 5) также берёт из окружения `LLM_URL`, `LLM_KEY`, `LLM_MODEL` (сервер локальной модели с API,
совместимым с OpenAI) и `PANEL_URL`, `PANEL_KEY` (брокер).

## 2. Исходные данные

Скачайте три файла из `data/sources.json` в `data/raw/` под указанными там именами и проверьте их:

```sh
python - <<'EOF'
import hashlib, json
for f in json.load(open("data/sources.json"))["files"]:
    h = hashlib.sha256(open(f"data/raw/{f['file']}", "rb").read()).hexdigest()
    print("ok " if h == f["sha256"] else "BAD", f["file"])
EOF
```

Каждая строка должна начинаться с `ok`. После этого файлы не изменяются (ADR-0008).

## 3. Озеро и хранилище

```sh
podman-compose up -d                        # HDFS, PostgreSQL с pgvector, Superset
sh pipeline/run_all.sh lake dbt stats       # зона raw → Parquet в зоне curated (Spark) → staging → Data Vault → витрины
```

- **lake:** `hdfs_put.sh` копирует исходные файлы в HDFS без изменений (зона raw). `spark_lake.py` удаляет повторы
  отзывов, приводит типы, пишет зону curated в Parquet и загружает staging в PostgreSQL.
- **dbt:** собирает представления staging, ядро Data Vault (хабы, связь, сателлиты) и витрины, затем выполняет тесты.
- **stats:** факторный, кластерный и дискриминантный анализ для вкладки «Сегменты игр» и объёмы таблиц.

Проверка: запуск завершается без ошибок, все тесты dbt пройдены, их результаты загружены в схему `meta`.

## 4. Выборки отзывов

```sh
python -m llm.sample
```

Пишет `data/work/samples/{pilot,train,dev,control}.jsonl`. Обучающая и проверочная выборки — из отзывов до 2022 года,
контрольная — 1000 отзывов 2022–2023 годов, по 200 на каждую оценку (ADR-0007). Порядок задан хешем идентификатора
отзыва, поэтому выборка каждый раз одна и та же.

## 5. Разметка языковыми моделями

```sh
python -m llm.panel_run                     # три учителя: dev, control и первые 20 000 отзывов train
python -m llm.label broker gemini-3.1-pro data/work/samples/control.jsonl data/work/labels/control --stage label-control
python -m llm.label broker grok-4.7       data/work/samples/control.jsonl data/work/labels/control --stage label-control
python -m llm.label broker claude-sonnet-5-5 data/work/samples/control.jsonl data/work/labels/control --stage label-control
```

- Учителя размечают данные для обучения; три сильные модели размечают только контрольную выборку — это эталон
  (ADR-0003). Общих моделей у двух групп нет.
- Каждый запрос записывается с числом токенов и стоимостью в `llm/ledger.jsonl`; клиент останавливается раньше, чем
  закончится бюджет, заданный в `llm/client.py`.
- Запуск продолжается с того места, где оборвался его выходной файл, поэтому его можно прервать и запустить снова.
- Однажды брокер учёл запросы claude-sonnet как сотни тысяч токенов при запросе в две тысячи. Теперь клиент
  останавливает модель, если хотя бы один её запрос учтён больше чем в 50 000 токенов.

Проверка: у каждой модели есть файл для каждой выборки в `data/work/labels/<выборка>/`, а запуск заканчивается
сообщением `all labelling chains finished`.

## 6. Модели-ученики, базовые методы, оценка

```sh
sh ml/run_experiments.sh
```

Сценарий по порядку:

1. строит цели обучения (`ml.prepare`): веса учителей на проверочной выборке, мягкие и жёсткие метки, эталон
   контрольной выборки;
2. обучает основную модель и вариант с одним учителем, каждую с тремя начальными значениями генератора (ADR-0004);
3. обучает DistilBERT — компактного ученика для потока;
4. запускает базовые методы и оценивает все методы на контрольной выборке (`data/work/eval/`);
5. выгружает все отзывы и получает для них предсказания основной модели;
6. вычисляет векторы для pgvector и экспортирует DistilBERT в ONNX для потребителя Kafka.

Обучение запускается через `ml/train.sh`. По умолчанию — на этой же машине; чтобы обучать на другой, задайте в
`TRAIN_RUNNER` команду, которая выполняет там `python <аргументы>`, а в `TRAIN_DIR` — рабочий каталог.

Проверка: `python -m ml.evaluate` печатает macro-F1 каждого метода; ученик заметно лучше базовых методов и близок к
учителям.

## 7. Предсказания в хранилище

```sh
sh pipeline/load_ml.sh modernbert-soft
```

Загружает разметку языковых моделей, предсказания основного запуска (он помечается основным), результаты оценки и
векторы, пересобирает dbt и статистику, затем дашборд. Если стек работает на другой машине, сначала скопируйте
туда `data/work/{labels,eval,gpu/weights.json,runs}`.

## 8. Дашборд и поток

Откройте <http://localhost:18088> и войдите как `admin` с паролем `SUPERSET_ADMIN_PASSWORD`. Дашборды находятся по
адресам `/superset/dashboard/reviews/` (шесть вкладок) и `/superset/dashboard/stream/`.

```sh
podman-compose --profile stream up -d --scale consumer=3 kafka consumer
podman-compose --profile jobs run --rm tools python -m stream.producer --rate 25
```

Продюсер отправляет в Kafka отзывы 2023 года; три потребителя классифицируют их моделью ONNX и пишут результат в
`stream.predictions`, который дашборд потока показывает каждые 10 секунд. Запуск с перегрузкой, описанный в отчёте,
шёл с `--rate 40`: его поминутная пропускная способность и задержка взяты из `stream.predictions` и сохранены в
`meta.load_log` как профиль `stream_overload`.

## 9. Эксперименты с хранением

```sh
podman-compose exec namenode sh /opt/pipeline/lake_export.sh       # копия зоны curated в Parquet для DuckDB
podman-compose --profile jobs run --rm tools python -m analysis.benchmarks jsonb fts engines
podman-compose --profile jobs run --rm --no-deps spark /opt/spark/bin/spark-submit --master local[8] \
    --driver-memory 8g --packages org.postgresql:postgresql:42.7.7 /opt/pipeline/spark_bench.py
```

JSONB против таблицы ядра, полнотекстовый поиск с индексом GIN и без него, одни и те же запросы в PostgreSQL, DuckDB
и Spark SQL; каждое время — медиана трёх запусков после прогревочного. Эксперимент с векторным поиском выполняется
на шаге 7, когда векторы загружены. Результаты пишутся в `meta.benchmarks` и выводятся на вкладке «Данные и
хранилище».
