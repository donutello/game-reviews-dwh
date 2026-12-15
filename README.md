# Курсовая работа по Big Data: почему у видеоигры такая оценка

Дисциплина «Технологии хранения больших данных». Хранилище отзывов Amazon Reviews 2023 (категория Video Games) и
нейросеть, которая находит в тексте отзыва причины оценки; нейросеть обучена дистилляцией на разметке языковых моделей.

- **Как пересобрать всё с нуля:** [docs/reproduce.md](docs/reproduce.md).
- **Стек:** озеро данных на HDFS и Spark, затем хранилище PostgreSQL (staging → ядро Data Vault → витрины по схеме
  «звезда», собираются dbt) и дашборд Superset поверх витрин. Модель-ученик ModernBERT находит жалобы и похвалу по 16
  аспектам в каждом отзыве, а Kafka передаёт новые отзывы компактной модели в формате ONNX.

## Структура

| Путь | Что там |
|---|---|
| `compose.yaml`, `infra/` | все сервисы; образы и начальные скрипты |
| `pipeline/` | загрузка в HDFS, задания Spark, сценарий оркестрации `run_all.sh` |
| `dbt/` | модели и тесты хранилища |
| `llm/` | перечень аспектов, клиент API, разметка, выборки |
| `ml/` | цели обучения, модель-ученик (`gpu/train.py`, запуск через `train.sh`), оценка качества, экспорт в ONNX |
| `analysis/` | факторный, кластерный и дискриминантный анализ; эксперименты с хранением |
| `stream/` | продюсер и потребитель Kafka |
| `dashboard/` | `spec.py` (что показывает дашборд) и `build.py` (импорт в Superset) |
| `data/raw/` | исходные файлы, скачиваются (адреса и контрольные суммы — в `data/sources.json`) |
| `docs/` | инструкция по пересборке и принятые решения (`docs/decisions/`) |

## Что нужно

Podman с podman-compose (или Docker Compose), Python 3.14 с пакетами из `requirements.txt` и для обучения —
видеокарта CUDA с 10 ГБ памяти.

```sh
python3.14 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

## Команды

```sh
podman-compose up -d                                   # HDFS, PostgreSQL, Superset (http://localhost:18088)
sh pipeline/run_all.sh lake dbt stats dashboard        # пакетный конвейер
podman-compose --profile stream up -d --scale consumer=3 kafka consumer   # демонстрация потока
podman-compose --profile jobs run --rm tools python -m stream.producer --rate 25
```

Полная последовательность, включая разметку языковыми моделями и обучение, — в [docs/reproduce.md](docs/reproduce.md).
