# udemy_lms

Udemy-class E-Commerce & LMS platform built with a strict Microservices Architecture.

## Architecture

| Service | Stack | Port | Database / Store |
| :--- | :--- | :--- | :--- |
| `gateway` | Nginx Reverse Proxy (`/api/v1`) | `8000` | — |
| `identity-service` | FastAPI, SQLAlchemy (async), Alembic | `8001` | `identity_db` (PostgreSQL), Redis |
| `catalog-service` | FastAPI, SQLAlchemy (async), Alembic | `8002` | `catalog_db` (PostgreSQL), Redis |
| `order-payment-service` | FastAPI, SQLAlchemy (async), Stripe SDK | `8003` | `order_db` (PostgreSQL), Redis |
| `learning-engagement-service` | FastAPI, ReportLab PDF, MinIO | `8004` | `learning_db` (PostgreSQL), Redis |
| `media-worker-service` | Go 1.22 (gRPC & HTTP), FFmpeg HLS | `8005` / `8006` | MinIO, Redis |
| `frontend` | Next.js 15 (App Router), TypeScript, Tailwind | `3000` | — |

Ports `8001`–`8006` are published on `127.0.0.1` only, for debugging. They bypass the gateway and include internal routes without login, so never expose them to a network.

`learning-engagement-service` gets signed video URLs from `media-worker-service` over gRPC (`GetSignedStreamUrl` in [proto/media_service.proto](proto/media_service.proto)). Callers must send a service token as `authorization` metadata. The Python stubs are generated during the image build.

Supporting infrastructure: PostgreSQL 16 (4 isolated databases), Redis 7, RabbitMQ 3, and MinIO (`raw-videos`, `hls-streams`, `thumbnails`, `certificates`).

## Requirements

- **Docker Desktop** (Docker Engine + Docker Compose v2)
- **8 GB+ RAM** (16 GB recommended) and **6–10 GB free disk space**

## Quick Start

```bash
cp .env.example .env
docker compose up --build -d --wait
```

- **Web App**: http://localhost:3000
- **API Gateway**: http://localhost:8000/api/v1 (Health: http://localhost:8000/health)
- **MinIO Console**: http://localhost:9001 (`minioadmin` / `minioadmin123`)
- **RabbitMQ Management**: http://localhost:15672 (`udemy` / `udemy_mq_pass`)

### Seeded Accounts & Coupons

| Role | Email | Password |
| :--- | :--- | :--- |
| Admin | `admin@udemy-clone.local` | `Admin123!` |
| Instructor | `instructor1@udemy-clone.local` / `instructor2@udemy-clone.local` | `Teach123!` |
| Student | `student1@udemy-clone.local` / `student2@udemy-clone.local` | `Learn123!` |

- `WELCOME50` — 50% off (organic, 37% instructor share)
- `INSTRUCTOR97` — 30% off (referral, 97% instructor share)

### Demo Videos

The seeded courses are created without video files. With the stack running, give every seeded video lecture a playable demo clip:

```bash
pip install httpx
python scripts/seed_demo_videos.py                    # generates a 30s test clip (needs ffmpeg)
python scripts/seed_demo_videos.py --video lesson.mp4 # or use your own MP4
```

Lectures that already have a video are skipped. Lecture durations are updated to match the clip.

### Payments and Webhooks

Sandbox checkout pays through `POST /orders/{id}/mock-pay`, as the signed-in buyer. It is refused when `PAYMENT_SANDBOX_MODE=false` or a live Stripe key is set, except for orders that cost nothing. `POST /webhooks/payment` only accepts events signed by Stripe, in every mode. Until `STRIPE_WEBHOOK_SECRET` is set to a real `whsec_...` value it rejects everything. To test webhooks locally, run `stripe listen --forward-to localhost:8000/api/v1/webhooks/payment` and use the secret it prints.

## End-to-End Integration Test

Run [tests/e2e_microservices_test.py](tests/e2e_microservices_test.py) directly with Python 3.12+, `httpx`, and `ffmpeg`:

```bash
pip install httpx
python tests/e2e_microservices_test.py
```
