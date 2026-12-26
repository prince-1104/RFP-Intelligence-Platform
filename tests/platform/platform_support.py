"""Helpers shared by the platform tests."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy.engine import URL

from rfp.core.config import Settings, get_settings

ROOT = Path(__file__).resolve().parents[2]


def platform_settings(database_url: str, migration_url: str | None = None, **values) -> Settings:
    return Settings(
        _env_file=None,
        app_env=values.pop("app_env", "test"),
        database_url=database_url,
        migration_database_url=migration_url,
        redis_url="redis://localhost:6379/0",
        qdrant_url="http://localhost:6333",
        **values,
    )


def shown(url: URL) -> str:
    return url.render_as_string(hide_password=False)


def alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "src/rfp/db/migrations"))
    return config


@contextmanager
def migration_settings(settings: Settings) -> Iterator[None]:
    """Alembic's env.py reads the process settings. Environment values win over any .env."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", settings.database_url.get_secret_value())
        patch.setenv("MIGRATION_DATABASE_URL", settings.migration_url.get_secret_value())
        patch.setenv("REDIS_URL", "redis://localhost:6379/0")
        patch.setenv("QDRANT_URL", "http://localhost:6333")
        patch.setenv("QDRANT_API_KEY", "")
        get_settings.cache_clear()
        try:
            yield
        finally:
            get_settings.cache_clear()
