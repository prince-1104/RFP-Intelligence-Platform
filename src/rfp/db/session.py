import math

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

from rfp.core.config import Settings


def create_db_engine(settings: Settings) -> Engine:
    """Engine for the API and workers, connected as the restricted app role."""
    timeout = math.ceil(settings.dependency_timeout_seconds)
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=timeout,
        connect_args={
            "connect_timeout": timeout,
            "options": f"-c statement_timeout={settings.db_statement_timeout_seconds * 1000}",
        },
    )


def create_migration_engine(settings: Settings) -> Engine:
    """Engine for Alembic, connected as the owner. Schema changes may run for a long time."""
    return create_engine(
        settings.migration_url.get_secret_value(),
        poolclass=NullPool,
        connect_args={"connect_timeout": 10},
    )
