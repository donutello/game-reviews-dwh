#!/bin/sh
# Подготовка служебной базы Superset и администратора, затем запуск сервера.
set -e
superset db upgrade
superset fab create-admin --username admin --firstname Admin --lastname User \
  --email admin@example.com --password "$SUPERSET_ADMIN_PASSWORD" || true
superset init
exec gunicorn --bind 0.0.0.0:8088 --workers 4 --worker-class gthread --threads 4 --timeout 300 \
  "superset.app:create_app()"
