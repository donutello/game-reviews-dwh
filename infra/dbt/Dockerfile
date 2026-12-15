# Python 3.14, не 3.15: dbt на 3.15 не запускается (библиотека mashumaro).
FROM docker.io/library/python:3.14-slim
RUN pip install --no-cache-dir dbt-core==1.12.8 dbt-postgres==1.11.0
ENTRYPOINT ["dbt"]
