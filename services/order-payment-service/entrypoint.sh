#!/bin/sh
set -eu

echo "[order-payment-service] Running Alembic migrations..."
alembic upgrade head

echo "[order-payment-service] Running initial coupon seed check..."
python seed.py

echo "[order-payment-service] Starting Uvicorn on port ${PORT:-8003}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8003}"
