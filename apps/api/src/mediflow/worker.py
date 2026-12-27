from celery import Celery

from mediflow.core.config import Settings, get_settings


def create_celery_app(settings: Settings | None = None) -> Celery:
    """Build the Celery app lazily so importing this module never reads settings."""

    resolved_settings = settings or get_settings()
    celery_app = Celery(
        "mediflow",
        broker=resolved_settings.redis_url,
        backend=resolved_settings.redis_url,
    )
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
    )
    return celery_app
