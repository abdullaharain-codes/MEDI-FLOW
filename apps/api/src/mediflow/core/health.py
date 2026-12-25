from dataclasses import dataclass

from redis import Redis
from sqlalchemy import text
from sqlalchemy.engine import Engine


@dataclass(frozen=True, slots=True)
class DependencyStatus:
    name: str
    ok: bool


def check_mysql(engine: Engine) -> DependencyStatus:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return DependencyStatus(name="mysql", ok=True)
    except Exception:
        return DependencyStatus(name="mysql", ok=False)


def check_redis(redis_client: Redis) -> DependencyStatus:
    try:
        redis_client.ping()
        return DependencyStatus(name="redis", ok=True)
    except Exception:
        return DependencyStatus(name="redis", ok=False)
