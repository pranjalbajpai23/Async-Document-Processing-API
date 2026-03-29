from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, HttpUrl


class JobSubmitURLRequest(BaseModel):
    url: str
    webhook_url: Optional[str] = None


class JobTimestamps(BaseModel):
    queued_at: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]


class JobResponse(BaseModel):
    job_id: str
    filename: Optional[str]
    source_url: Optional[str]
    status: str
    retries: int
    error_message: Optional[str]
    result: Optional[Dict[str, Any]]
    webhook_url: Optional[str]
    timestamps: JobTimestamps

    class Config:
        from_attributes = True


class JobListResponse(BaseModel):
    total: int
    jobs: list[JobResponse]
