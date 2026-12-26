import logging
from dataclasses import dataclass

from redis import Redis
from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DependencyStatus:
    name: str
    ok: bool


def check_mysql(engine: Engine) -> DependencyStatus:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return DependencyStatus(name="mysql", ok=True)
    except Exception as exc:
        # Log only the exception class name; never log connection strings or tracebacks.
        logger.warning("mysql health check failed: %s", type(exc).__name__)
        return DependencyStatus(name="mysql", ok=False)


def check_redis(redis_client: Redis) -> DependencyStatus:
    try:
        redis_client.ping()
        return DependencyStatus(name="redis", ok=True)
    except Exception as exc:
        # Log only the exception class name; never log connection strings or tracebacks.
        logger.warning("redis health check failed: %s", type(exc).__name__)
        return DependencyStatus(name="redis", ok=False)
