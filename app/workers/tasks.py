import logging
import random
import time
from datetime import datetime

import httpx
from celery import Task

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.job import Job

logger = logging.getLogger(__name__)


def _get_job(db, job_id: str) -> Job:
    return db.query(Job).filter(Job.id == job_id).first()


def _mock_process_document(filename: str, source_url: str) -> dict:
    delay = random.randint(10, 20)
    logger.info("Processing document '%s' — estimated %ds", filename or source_url, delay)
    time.sleep(delay)

    word_count = random.randint(200, 5000)
    pages = random.randint(1, 50)

    return {
        "summary": "Document processed successfully.",
        "word_count": word_count,
        "page_count": pages,
        "language": "en",
        "entities_detected": random.randint(0, 20),
        "sentiment": random.choice(["positive", "neutral", "negative"]),
        "processing_time_seconds": delay,
    }


def _fire_webhook(webhook_url: str, payload: dict):
    try:
        with httpx.Client(timeout=10) as client:
            resp = client.post(webhook_url, json=payload)
            logger.info("Webhook delivered to %s — HTTP %s", webhook_url, resp.status_code)
    except Exception as exc:
        logger.warning("Webhook delivery failed for %s: %s", webhook_url, exc)


class BaseProcessingTask(Task):
    abstract = True

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        job_id = args[0] if args else kwargs.get("job_id")
        if not job_id:
            return
        db = SessionLocal()
        try:
            job = _get_job(db, job_id)
            if job and job.status != "failed":
                job.status = "failed"
                job.error_message = str(exc)
                job.completed_at = datetime.utcnow()
                db.commit()
                logger.error("Job %s marked failed via on_failure hook: %s", job_id, exc)
        finally:
            db.close()


@celery_app.task(
    bind=True,
    base=BaseProcessingTask,
    name="process_document",
    max_retries=settings.MAX_RETRIES,
    default_retry_delay=5,
)
def process_document(self, job_id: str):
    db = SessionLocal()
    try:
        job = _get_job(db, job_id)
        if not job:
            logger.error("Job %s not found in database.", job_id)
            return

        job.status = "processing"
        job.started_at = datetime.utcnow()
        db.commit()
        logger.info("Job %s started processing.", job_id)

        should_fail = random.random() < 0.1
        if should_fail and job.retries < settings.MAX_RETRIES:
            raise RuntimeError("Simulated transient processing error.")

        result = _mock_process_document(job.filename, job.source_url)

        job.status = "completed"
        job.result = result
        job.completed_at = datetime.utcnow()
        db.commit()
        logger.info("Job %s completed successfully.", job_id)

        if job.webhook_url:
            _fire_webhook(job.webhook_url, {"job_id": job_id, "status": "completed", "result": result})

    except Exception as exc:
        db.rollback()
        job = _get_job(db, job_id)
        if job:
            job.retries += 1
            job.status = "queued"
            db.commit()

        logger.warning("Job %s failed (attempt %d): %s", job_id, self.request.retries + 1, exc)
        try:
            raise self.retry(exc=exc, countdown=5 * (self.request.retries + 1))
        except self.MaxRetriesExceededError:
            job = _get_job(db, job_id)
            if job:
                job.status = "failed"
                job.error_message = str(exc)
                job.completed_at = datetime.utcnow()
                db.commit()
            logger.error("Job %s permanently failed after %d retries.", job_id, settings.MAX_RETRIES)
    finally:
        db.close()
