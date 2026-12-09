FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY services/learning-engagement-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY services/learning-engagement-service/alembic.ini ./alembic.ini
COPY services/learning-engagement-service/alembic ./alembic
COPY services/learning-engagement-service/app ./app
COPY services/learning-engagement-service/seed.py ./seed.py
COPY services/learning-engagement-service/entrypoint.sh ./entrypoint.sh
COPY proto ./proto

RUN sed -i 's/\r$//' /app/entrypoint.sh && chmod +x /app/entrypoint.sh

EXPOSE 8004

ENTRYPOINT ["/app/entrypoint.sh"]
