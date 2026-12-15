# Задания на Python: загрузка, статистика, эксперименты, продюсер и потребитель Kafka, импорт дашборда.
# Python 3.14, не 3.15: у onnxruntime (потребитель Kafka) ещё нет сборки для 3.15.
FROM docker.io/library/python:3.14-slim
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
