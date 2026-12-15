FROM docker.io/apache/superset:6.1.0
USER root
# Образ не содержит драйвера PostgreSQL. Superset работает на SQLAlchemy 1.4, где драйвер PostgreSQL — psycopg2
# (psycopg 3 поддерживается только с SQLAlchemy 2.0); остальной код проекта использует psycopg 3.
RUN uv pip install --python /app/.venv/bin/python --no-cache psycopg2-binary==2.9.13 \
 || /app/.venv/bin/pip install --no-cache-dir psycopg2-binary==2.9.13
COPY superset_config.py /app/superset_config.py
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh
USER superset
CMD ["/app/start.sh"]
