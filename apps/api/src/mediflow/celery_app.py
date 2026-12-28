"""Worker and beat process entrypoint; configures redacting logs before Celery starts."""

from mediflow.core.config import get_settings
from mediflow.core.logging import configure_logging
from mediflow.worker import create_celery_app

configure_logging(get_settings().log_level)
celery_app = create_celery_app()
