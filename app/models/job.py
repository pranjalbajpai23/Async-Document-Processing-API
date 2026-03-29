import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON

from app.core.database import Base


def generate_uuid():
    return str(uuid.uuid4())


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True, default=generate_uuid)
    filename = Column(String, nullable=True)
    source_url = Column(String, nullable=True)
    status = Column(String, default="queued")  # queued | processing | completed | failed
    retries = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    result = Column(JSON, nullable=True)
    webhook_url = Column(String, nullable=True)
    celery_task_id = Column(String, nullable=True)

    queued_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    def to_dict(self):
        return {
            "job_id": self.id,
            "filename": self.filename,
            "source_url": self.source_url,
            "status": self.status,
            "retries": self.retries,
            "error_message": self.error_message,
            "result": self.result,
            "webhook_url": self.webhook_url,
            "timestamps": {
                "queued_at": self.queued_at.isoformat() if self.queued_at else None,
                "started_at": self.started_at.isoformat() if self.started_at else None,
                "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            },
        }
