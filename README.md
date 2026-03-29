# Async Document Processing API

A backend system that accepts document submissions and processes them asynchronously using FastAPI, Celery, and Redis. Users can track job progress through a REST API.

---

## Architecture

```
Client
  │
  ▼
FastAPI (API layer)
  │  ├─ POST /api/v1/jobs/upload  → accepts file upload
  │  ├─ POST /api/v1/jobs/url     → accepts document URL
  │  ├─ GET  /api/v1/jobs/{id}    → job status + result
  │  ├─ GET  /api/v1/jobs         → list all jobs
  │  └─ DELETE /api/v1/jobs/{id}  → remove a job
  │
  ▼
Redis (message broker + result backend)
  │
  ▼
Celery Worker(s)
  │  - picks up jobs from the queue
  │  - simulates processing with a 10–20s delay
  │  - updates job state: queued → processing → completed / failed
  │  - retries up to 3 times on transient failures
  │  - fires webhook callback on completion (optional)
  │
  ▼
SQLite / PostgreSQL (job persistence)
```

Flower (Celery dashboard) is included for monitoring worker activity.

---

## Job States

| State        | Meaning                                         |
|------------- |------------------------------------------------ |
| `queued`     | Job accepted, waiting for a worker              |
| `processing` | Worker has picked up the job                    |
| `completed`  | Processing finished, result available           |
| `failed`     | All retry attempts exhausted                    |

---

## Quick Start (Docker — recommended)

**Requirements:** Docker and Docker Compose installed.

```bash
git clone git@github.com:pranjalbajpai23/Async-Document-Processing-API.git
cd doc-processor

cp .env.example .env

docker compose up --build
```

Services:

| Service | URL                          |
|---------|------------------------------|
| API     | http://localhost:8000        |
| Docs    | http://localhost:8000/docs   |
| Flower  | http://localhost:5555        |

---

## Manual Setup (local)

**Requirements:** Python 3.12+, Redis running locally.

```bash
git clone <your-repo-url>
cd doc-processor

python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Edit .env if Redis is on a non-default port

# Terminal 1 — API server
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Celery worker
celery -A app.core.celery_app.celery_app worker --loglevel=info

# Terminal 3 (optional) — Flower monitoring
celery -A app.core.celery_app.celery_app flower --port=5555
```

---

## API Reference

### Submit a file upload

```http
POST /api/v1/jobs/upload
Content-Type: multipart/form-data

file=<binary>
webhook_url=https://your-server.com/callback   # optional
```

### Submit a document URL

```http
POST /api/v1/jobs/url
Content-Type: application/json

{
  "url": "https://example.com/document.pdf",
  "webhook_url": "https://your-server.com/callback"
}
```

### Get job status

```http
GET /api/v1/jobs/{job_id}
```

Response:

```json
{
  "job_id": "3f2c1a...",
  "status": "completed",
  "filename": "report.pdf",
  "result": {
    "summary": "Document processed successfully.",
    "word_count": 1842,
    "page_count": 7,
    "language": "en",
    "entities_detected": 5,
    "sentiment": "neutral",
    "processing_time_seconds": 14
  },
  "timestamps": {
    "queued_at": "2024-01-15T10:00:00Z",
    "started_at": "2024-01-15T10:00:02Z",
    "completed_at": "2024-01-15T10:00:16Z"
  }
}
```

### List all jobs

```http
GET /api/v1/jobs?status=completed&limit=20&offset=0
```

### Delete a job

```http
DELETE /api/v1/jobs/{job_id}
```

### Health check

```http
GET /health
```

---

## Running Tests

```bash
pip install pytest pytest-asyncio httpx
pytest tests/ -v
```

---

## Configuration

All settings can be overridden via environment variables or a `.env` file:

| Variable             | Default                      | Description                          |
|----------------------|------------------------------|--------------------------------------|
| `REDIS_URL`          | `redis://localhost:6379/0`   | Redis broker URL                     |
| `DATABASE_URL`       | `sqlite:///./jobs.db`        | SQLAlchemy DB URL                    |
| `UPLOAD_DIR`         | `./uploads`                  | Directory for uploaded files         |
| `MAX_UPLOAD_SIZE_MB` | `20`                         | Max allowed upload size              |
| `MAX_RETRIES`        | `3`                          | Max Celery retry attempts            |
| `RATE_LIMIT`         | `20/minute`                  | API rate limit per IP                |

---

## Design Decisions

**FastAPI + Celery + Redis** — FastAPI handles HTTP with async support, Celery manages background task execution, and Redis acts as both the message broker and result backend. This trio is well-understood, production-proven, and straightforward to scale horizontally by adding more workers.

**SQLite for persistence** — Used by default for zero-config local development. Swappable to PostgreSQL by changing `DATABASE_URL`. All job state (including retries, timestamps, and results) is stored in the database rather than relying purely on the Celery result backend, so jobs survive worker restarts.

**10% random failure simulation** — The worker intentionally fails ~10% of processing attempts to demonstrate the retry mechanism working end-to-end. Retries use exponential backoff (5s × attempt).

**Flower included** — The Docker Compose setup includes Flower for real-time visibility into workers, task queues, and task history without any extra configuration.

**Rate limiting** — SlowAPI applies per-IP rate limits on submission endpoints to prevent abuse. The default is 20 requests/minute and is configurable.

**Webhook callbacks** — When a `webhook_url` is provided at submission time, the worker POSTs the completed result to that URL. Webhook failures are logged but do not affect the job status.
