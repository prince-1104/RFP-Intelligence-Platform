"""Helpers shared by the platform tests."""

from sqlalchemy.engine import URL

from rfp.core.config import Settings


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
