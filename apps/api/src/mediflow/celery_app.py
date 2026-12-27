"""Worker process entrypoint only; importing mediflow.worker stays side-effect free."""

from mediflow.worker import create_celery_app

celery_app = create_celery_app()
