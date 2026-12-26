"""A fresh PostgreSQL database per test session, with separate owner and app roles.

Set RFP_TEST_DATABASE_URL to the owner role of a local or CI server. The named database is only
used to connect; tests run in a new database that is dropped afterwards.

Do not add an __init__.py here: a regular package named ``platform`` would hide the standard
library module of the same name.
"""

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import psycopg
import pytest
from alembic import command
from platform_support import alembic_config, migration_settings, platform_settings, shown
from psycopg import sql
from sqlalchemy.engine import URL, Engine, make_url

from rfp.core.config import Settings
from rfp.db.roles import create_app_role
from rfp.db.session import create_db_engine, create_migration_engine


@dataclass(frozen=True)
class PlatformDatabase:
    settings: Settings
    owner_url: URL
    app_url: URL
    owner: Engine
    app: Engine


@pytest.fixture(scope="session")
def platform_db() -> Iterator[PlatformDatabase]:
    configured = os.environ.get("RFP_TEST_DATABASE_URL")
    if not configured:
        pytest.skip("RFP_TEST_DATABASE_URL is not set; PostgreSQL tests did not run")
    server = make_url(configured)
    suffix = uuid.uuid4().hex[:12]
    owner_url = server.set(database=f"rfp_test_{suffix}")
    app_url = owner_url.set(username=f"rfp_app_{suffix}", password=uuid.uuid4().hex)
    admin = shown(server.set(drivername="postgresql"))
    names = {"db": sql.Identifier(owner_url.database), "role": sql.Identifier(app_url.username)}
    with psycopg.connect(admin, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {db}").format(**names))
    settings = platform_settings(shown(app_url), shown(owner_url))
    owner, app = create_migration_engine(settings), create_db_engine(settings)
    try:
        create_app_role(settings)
        with migration_settings(settings):
            command.upgrade(alembic_config(), "head")
        yield PlatformDatabase(settings, owner_url, app_url, owner, app)
    finally:
        app.dispose()
        owner.dispose()
        with psycopg.connect(admin, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP DATABASE {db} WITH (FORCE)").format(**names))
            connection.execute(sql.SQL("DROP ROLE IF EXISTS {role}").format(**names))
