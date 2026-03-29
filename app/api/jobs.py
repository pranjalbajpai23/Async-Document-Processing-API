import logging
import os
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.job import Job
from app.models.schemas import JobListResponse, JobResponse, JobSubmitURLRequest
from app.workers.tasks import process_document

logger = logging.getLogger(__name__)
router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


def _serialize_job(job: Job) -> dict:
    data = job.to_dict()
    return {
        "job_id": data["job_id"],
        "filename": data["filename"],
        "source_url": data["source_url"],
        "status": data["status"],
        "retries": data["retries"],
        "error_message": data["error_message"],
        "result": data["result"],
        "webhook_url": data["webhook_url"],
        "timestamps": data["timestamps"],
    }


@router.post("/jobs/upload", response_model=JobResponse, status_code=202)
@limiter.limit(settings.RATE_LIMIT)
async def submit_upload_job(
    request: Request,
    file: UploadFile = File(...),
    webhook_url: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content = await file.read()
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_MB}MB limit.")

    job_id = str(uuid.uuid4())
    ext = os.path.splitext(file.filename or "upload")[1]
    save_name = f"{job_id}{ext}"
    save_path = os.path.join(settings.UPLOAD_DIR, save_name)

    with open(save_path, "wb") as f:
        f.write(content)

    job = Job(
        id=job_id,
        filename=file.filename,
        webhook_url=webhook_url,
        status="queued",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    task = process_document.apply_async(args=[job_id])
    job.celery_task_id = task.id
    db.commit()

    logger.info("Job %s queued for file '%s'.", job_id, file.filename)
    return _serialize_job(job)


@router.post("/jobs/url", response_model=JobResponse, status_code=202)
@limiter.limit(settings.RATE_LIMIT)
async def submit_url_job(
    request: Request,
    body: JobSubmitURLRequest,
    db: Session = Depends(get_db),
):
    job_id = str(uuid.uuid4())

    job = Job(
        id=job_id,
        source_url=body.url,
        webhook_url=body.webhook_url,
        status="queued",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    task = process_document.apply_async(args=[job_id])
    job.celery_task_id = task.id
    db.commit()

    logger.info("Job %s queued for URL '%s'.", job_id, body.url)
    return _serialize_job(job)


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job_status(job_id: str, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return _serialize_job(job)


@router.get("/jobs", response_model=JobListResponse)
def list_jobs(
    status: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    query = db.query(Job)
    if status:
        valid = {"queued", "processing", "completed", "failed"}
        if status not in valid:
            raise HTTPException(status_code=400, detail=f"Invalid status. Choose from: {valid}")
        query = query.filter(Job.status == status)

    total = query.count()
    jobs = query.order_by(Job.queued_at.desc()).offset(offset).limit(limit).all()
    return {"total": total, "jobs": [_serialize_job(j) for j in jobs]}


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    db.delete(job)
    db.commit()
    logger.info("Job %s deleted.", job_id)
