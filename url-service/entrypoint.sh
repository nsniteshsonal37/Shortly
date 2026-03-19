#!/bin/sh

echo "Waiting for database..."
sleep 5

echo "Running migrations..."
alembic upgrade head

echo "Starting API..."

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --log-level critical \
  --port 8000 \
  --proxy-headers \
  --forwarded-allow-ips="*"