import io
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from app.main import app
from app.core.database import get_db
from app.models.job import Job

client = TestClient(app)


def make_mock_db(job: Job):
    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_query.filter.return_value.first.return_value = job
    mock_query.count.return_value = 1
    mock_query.order_by.return_value.offset.return_value.limit.return_value.all.return_value = [job]
    mock_db.query.return_value = mock_query
    return mock_db


def override_db(mock_db):
    def _override():
        yield mock_db
    app.dependency_overrides[get_db] = _override


def teardown_function():
    app.dependency_overrides.clear()


@patch("app.api.jobs.process_document")
def test_submit_url_job(mock_task):
    mock_task.apply_async.return_value = MagicMock(id="celery-task-abc")

    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = None
    override_db(mock_db)

    response = client.post(
        "/api/v1/jobs/url",
        json={"url": "https://example.com/sample.pdf"},
    )
    assert response.status_code == 202
    data = response.json()
    assert "job_id" in data
    assert data["status"] == "queued"
    assert data["source_url"] == "https://example.com/sample.pdf"


@patch("app.api.jobs.process_document")
def test_submit_upload_job(mock_task):
    mock_task.apply_async.return_value = MagicMock(id="celery-task-xyz")

    mock_db = MagicMock()
    override_db(mock_db)

    file_content = b"%PDF-1.4 mock content"
    response = client.post(
        "/api/v1/jobs/upload",
        files={"file": ("test.pdf", io.BytesIO(file_content), "application/pdf")},
    )
    assert response.status_code == 202
    data = response.json()
    assert "job_id" in data
    assert data["filename"] == "test.pdf"


def test_get_job_not_found():
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = None
    override_db(mock_db)

    response = client.get("/api/v1/jobs/nonexistent-id")
    assert response.status_code == 404


def test_get_job_found():
    from datetime import datetime

    job = Job(
        id="test-job-1",
        filename="doc.pdf",
        source_url=None,
        status="completed",
        retries=0,
        error_message=None,
        result={"word_count": 500},
        webhook_url=None,
        celery_task_id="abc",
        queued_at=datetime.utcnow(),
        started_at=datetime.utcnow(),
        completed_at=datetime.utcnow(),
    )
    mock_db = make_mock_db(job)
    override_db(mock_db)

    response = client.get("/api/v1/jobs/test-job-1")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    assert data["result"]["word_count"] == 500


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
