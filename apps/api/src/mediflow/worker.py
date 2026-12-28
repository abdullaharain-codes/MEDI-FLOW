"""Celery app, outbox beat task, and worker/beat logging setup."""

from __future__ import annotations

from functools import partial
from typing import Any

from celery import Celery
from celery.signals import beat_init, worker_init, worker_process_init

from mediflow.core.config import Settings, get_settings
from mediflow.core.db import create_db_engine
from mediflow.core.email import DEFAULT_OUTBOX_DIR, LocalEmailAdapter
from mediflow.core.logging import configure_logging
from mediflow.core.security import Crypto
from mediflow.modules.identity.outbox import publish_pending

BEAT_SCHEDULE_NAME = "publish-outbox"
BEAT_INTERVAL_SECONDS = 10.0


def _setup_worker_logging(level: str, **_kwargs: Any) -> None:
    configure_logging(level)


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
        worker_hijack_root_logger=False,
        beat_schedule={
            BEAT_SCHEDULE_NAME: {
                "task": "mediflow.publish_outbox",
                "schedule": BEAT_INTERVAL_SECONDS,
            }
        },
    )

    @celery_app.task(name="mediflow.publish_outbox")  # type: ignore[untyped-decorator]
    def publish_outbox() -> dict[str, int]:
        if resolved_settings.app_env != "local":
            raise RuntimeError(
                "Outbox publishing via LocalEmailAdapter is only allowed when app_env is 'local'"
            )
        engine = create_db_engine(resolved_settings)
        crypto = Crypto.from_hex(resolved_settings.app_encryption_key)
        adapter = LocalEmailAdapter(DEFAULT_OUTBOX_DIR)
        try:
            report = publish_pending(engine, adapter, crypto)
        finally:
            engine.dispose()
        return {
            "published": report.published,
            "retried": report.retried,
            "failed": report.failed,
        }

    setup_logging = partial(_setup_worker_logging, resolved_settings.log_level)
    for signal in (worker_init, worker_process_init, beat_init):
        signal.connect(setup_logging, weak=False)
    return celery_app
