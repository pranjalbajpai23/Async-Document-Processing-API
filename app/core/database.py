import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def init_db():
    from app.models import job  # noqa: F401 — triggers model registration
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables initialized.")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
