from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings, normalize_database_url
from app.core.logging import get_logger

logger = get_logger(__name__)


def build_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or SQLite."""
    url = normalize_database_url(database_url or get_settings().sqlalchemy_database_url)
    connect_args: dict[str, object] = {}
    engine_kwargs: dict[str, object] = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    else:
        connect_args["connect_timeout"] = 10
        engine_kwargs["pool_recycle"] = 300
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 5

    return create_engine(
        url,
        connect_args=connect_args,
        **engine_kwargs,
    )


@lru_cache
def get_engine() -> Engine:
    """Return the singleton SQLAlchemy Engine."""
    return build_engine()


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the singleton SQLAlchemy sessionmaker."""
    return sessionmaker(autocommit=False, autoflush=False, bind=get_engine())


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_connection(engine: Engine | None = None) -> tuple[bool, str | None]:
    """Execute a lightweight SELECT 1 query to verify database reachability."""
    target_engine = engine or get_engine()
    try:
        with target_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        logger.warning("database_health_check_failed", error=str(exc))
        return False, str(exc.__class__.__name__)
