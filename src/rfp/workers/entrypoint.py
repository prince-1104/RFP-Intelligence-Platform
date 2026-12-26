from celery.signals import worker_init

from rfp.core.config import get_settings
from rfp.db.roles import DatabaseRoleError, check_app_role
from rfp.db.session import create_db_engine
from rfp.workers.celery_app import create_celery

app = create_celery()


@worker_init.connect
def verify_database_role(**_: object) -> None:
    """Runs in the worker only, not for `celery inspect`."""
    settings = get_settings()
    engine = create_db_engine(settings)
    try:
        check_app_role(settings, engine)
    except DatabaseRoleError as exc:
        # Celery logs and ignores ordinary exceptions from signal handlers.
        raise SystemExit(f"{exc.code}: {exc.message}") from None
    finally:
        engine.dispose()
