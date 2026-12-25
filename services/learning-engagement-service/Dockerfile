FROM python:3.12-slim AS proto
WORKDIR /gen
RUN pip install --no-cache-dir grpcio-tools==1.68.1
COPY proto ./proto
RUN mkdir out && python -m grpc_tools.protoc -Iproto --python_out=out --grpc_python_out=out proto/media_service.proto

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
COPY --from=proto /gen/out ./

RUN sed -i 's/\r$//' /app/entrypoint.sh && chmod +x /app/entrypoint.sh

EXPOSE 8004

ENTRYPOINT ["/app/entrypoint.sh"]
