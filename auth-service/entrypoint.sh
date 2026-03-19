#!/bin/sh
set -e

echo "Waiting for database..."
until pg_isready -h auth-db -p 5432; do
  echo "DB not ready..."
  sleep 2
done

echo "Running migrations..."
alembic upgrade head

echo "Starting API"

exec python -m app.run
