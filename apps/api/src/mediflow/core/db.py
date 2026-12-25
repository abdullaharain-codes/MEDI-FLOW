from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from mediflow.core.config import Settings


def create_db_engine(settings: Settings) -> Engine:
    """Create a synchronous SQLAlchemy engine.

    SQLAlchemy is used with PyMySQL (sync) per architecture; no raw SQL strings.
    """

    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        future=True,
    )
