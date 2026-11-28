"""Database initialization and connectivity verification script.

Run directly with:
    python -m app.db.init_db
"""

import sys

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.base import Base
from app.db.session import check_database_connection, get_engine

# Ensure all ORM models are imported so Base.metadata registers every table.
from app.models import (  # noqa: F401
    agent_run,
    conversation,
    evaluation,
    paper,
    query_log,
    research_intelligence,
    user,
    workspace,
)

logger = get_logger(__name__)


def init_db() -> bool:
    """Verify database connectivity and create tables if they do not exist."""
    settings = get_settings()
    engine = get_engine()

    connected, error = check_database_connection(engine)
    if not connected:
        logger.error(
            "database_initialization_failed",
            reason=error,
            database_host=settings.POSTGRES_HOST,
            database_port=settings.POSTGRES_PORT,
            database_name=settings.POSTGRES_DB,
        )
        return False

    try:
        Base.metadata.create_all(bind=engine)
        logger.info("database_tables_initialized", tables=list(Base.metadata.tables.keys()))
        return True
    except SQLAlchemyError as exc:
        logger.exception("database_schema_creation_failed", error=str(exc))
        return False


if __name__ == "__main__":
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, json_logs=False)
    ok = init_db()
    sys.exit(0 if ok else 1)
