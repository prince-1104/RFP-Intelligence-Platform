"""The app must run as a role that PostgreSQL's row-level security applies to."""

import importlib
import json
import logging
import uuid

import psycopg
import pytest
from celery.signals import worker_init
from fastapi.testclient import TestClient
from platform_support import platform_settings, shown
from psycopg import sql
from pydantic import ValidationError
from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from rfp import cli
from rfp.api.app import create_app
from rfp.core.config import get_settings
from rfp.db.roles import (
    DatabaseRoleError,
    check_app_role,
    create_app_role,
    role_bypasses_row_security,
)
from rfp.db.session import create_db_engine, create_migration_engine

OWNER = "postgresql+psycopg://rfp:owner-secret@localhost:5432/rfp"
APP = "postgresql+psycopg://rfp_app:app-secret@localhost:5432/rfp"
UNREACHABLE = "postgresql+psycopg://rfp_app:app-secret@127.0.0.1:1/rfp"


def test_migration_url_falls_back_and_blank_means_unset():
    assert platform_settings(APP).migration_url.get_secret_value() == APP
    assert platform_settings(APP, "").migration_url.get_secret_value() == APP
    configured = platform_settings(APP, OWNER)
    assert configured.migration_url.get_secret_value() == OWNER
    assert "owner-secret" not in repr(configured)


@pytest.mark.parametrize(
    "values",
    [
        {"migration_url": "sqlite:///rfp"},
        {"db_statement_timeout_seconds": 0},
        {"db_statement_timeout_seconds": 301},
        {"app_env": "staging"},
    ],
)
def test_invalid_database_settings(values):
    with pytest.raises(ValidationError):
        platform_settings(APP, **values)


@pytest.mark.parametrize(
    "database_url,migration_url,code",
    [
        (OWNER, OWNER, "app_role_is_owner"),
        (OWNER, None, "app_role_is_owner"),
        ("postgresql+psycopg://rfp_app@localhost/rfp", OWNER, "app_role_credentials_missing"),
        ("postgresql+psycopg://rfp_app:x@localhost/other", OWNER, "database_mismatch"),
    ],
)
def test_role_setup_refuses_unsafe_settings_before_connecting(database_url, migration_url, code):
    with pytest.raises(DatabaseRoleError) as error:
        create_app_role(platform_settings(database_url, migration_url))
    assert error.value.code == code
    assert "secret" not in str(error.value)


def test_cli_reports_the_same_role_mistake(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: platform_settings(OWNER))
    assert cli.main(["create-app-role"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.err)["error"] == "app_role_is_owner"
    assert "owner-secret" not in captured.out + captured.err


@pytest.mark.parametrize("unsafe", [True, False])
def test_prod_starts_only_with_a_safe_role(monkeypatch, unsafe):
    monkeypatch.setattr("rfp.db.roles.role_bypasses_row_security", lambda engine: unsafe)
    app = create_app(platform_settings(APP, app_env="prod"), {})
    if not unsafe:
        with TestClient(app) as client:
            assert client.get("/health/live").status_code == 200
        return
    with pytest.raises(DatabaseRoleError, match="ignores row-level security"), TestClient(app):
        pass


@pytest.mark.parametrize("unsafe", [True, False])
def test_prod_worker_starts_only_with_a_safe_role(monkeypatch, unsafe):
    for name, value in {
        "APP_ENV": "prod",
        "DATABASE_URL": APP,
        "MIGRATION_DATABASE_URL": "",
        "REDIS_URL": "redis://localhost:6379/0",
        "QDRANT_URL": "http://localhost:6333",
        "QDRANT_API_KEY": "",
        "STORAGE_BACKEND": "r2",  # a developer's .env says local, which prod refuses
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    monkeypatch.setattr("rfp.db.roles.role_bypasses_row_security", lambda engine: unsafe)
    try:
        entrypoint = importlib.import_module("rfp.workers.entrypoint")
        # Through the signal, as Celery does: it swallows ordinary exceptions but not SystemExit.
        if unsafe:
            with pytest.raises(SystemExit, match="database_role_unsafe"):
                worker_init.send(sender=entrypoint.app)
        else:
            worker_init.send(sender=entrypoint.app)
    finally:
        get_settings.cache_clear()


def test_dev_warns_about_an_unsafe_role(monkeypatch, caplog):
    monkeypatch.setattr("rfp.db.roles.role_bypasses_row_security", lambda engine: True)
    monkeypatch.setattr(logging.getLogger("rfp"), "propagate", True)
    settings = platform_settings(APP, app_env="dev")
    with caplog.at_level(logging.WARNING, logger="rfp.db.roles"):
        check_app_role(settings, create_db_engine(settings))
    assert [r.message for r in caplog.records] == ["database_role_bypasses_row_security"]


def test_unanswered_check_blocks_prod_only():
    for app_env in ("dev", "test"):
        settings = platform_settings(UNREACHABLE, app_env=app_env)
        check_app_role(settings, create_db_engine(settings))
    settings = platform_settings(UNREACHABLE, app_env="prod")
    with pytest.raises(DatabaseRoleError) as error:
        check_app_role(settings, create_db_engine(settings))
    assert error.value.code == "database_role_unverified"
    assert error.value.__cause__ is None and "app-secret" not in str(error.value)


@pytest.mark.integration
def test_app_role_reads_and_writes_rows(platform_db):
    identifier = uuid.uuid4()
    with platform_db.app.begin() as connection:
        connection.execute(
            text("INSERT INTO bids (id, title) VALUES (:id, 'role test')"), {"id": identifier}
        )
        title = connection.execute(
            text("SELECT title FROM bids WHERE id = :id"), {"id": identifier}
        ).scalar()
        deleted = connection.execute(text("DELETE FROM bids WHERE id = :id"), {"id": identifier})
    assert title == "role test" and deleted.rowcount == 1


@pytest.mark.integration
@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE intruder (id int)",
        "ALTER TABLE bids ADD COLUMN intruder int",
        "ALTER TABLE bids DISABLE ROW LEVEL SECURITY",
        "DROP TABLE bids CASCADE",
        "TRUNCATE bids CASCADE",
        "CREATE ROLE intruder",
    ],
)
def test_app_role_cannot_change_the_schema(platform_db, statement):
    with platform_db.app.connect() as connection, pytest.raises(ProgrammingError) as error:
        connection.execute(text(statement))
    assert isinstance(error.value.orig, psycopg.errors.InsufficientPrivilege)


@pytest.mark.integration
def test_role_check_separates_owner_and_app(platform_db):
    assert role_bypasses_row_security(platform_db.owner)
    assert not role_bypasses_row_security(platform_db.app)


@pytest.mark.integration
def test_membership_in_a_superuser_role_is_unsafe(platform_db):
    names = {
        "group": sql.Identifier(platform_db.owner_url.username),
        "role": sql.Identifier(platform_db.app_url.username),
    }
    conninfo = shown(platform_db.owner_url.set(drivername="postgresql"))
    with psycopg.connect(conninfo, autocommit=True) as connection:
        connection.execute(sql.SQL("GRANT {group} TO {role}").format(**names))
        try:
            assert role_bypasses_row_security(platform_db.app)
        finally:
            connection.execute(sql.SQL("REVOKE {group} FROM {role}").format(**names))
    assert not role_bypasses_row_security(platform_db.app)


@pytest.mark.integration
def test_later_tables_are_granted_automatically(platform_db):
    with platform_db.owner.begin() as connection:
        connection.execute(text("CREATE TABLE later (id serial PRIMARY KEY, name text)"))
    try:
        with platform_db.app.begin() as connection:
            connection.execute(text("INSERT INTO later (name) VALUES ('a')"))
            assert connection.execute(text("SELECT count(*) FROM later")).scalar() == 1
    finally:
        with platform_db.owner.begin() as connection:
            connection.execute(text("DROP TABLE later"))


@pytest.mark.integration
def test_role_setup_repeats_and_changes_the_password(platform_db):
    original = shown(platform_db.app_url)
    owner = shown(platform_db.owner_url)
    # Characters that break naive quoting in both URLs and SQL.
    changed = shown(platform_db.app_url.set(password="p'a\"s:s/w@r%d ₹"))
    try:
        assert create_app_role(platform_settings(changed, owner)) == "updated"
        engine = create_db_engine(platform_settings(changed))
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar() == 1
        engine.dispose()
        stale = create_db_engine(platform_settings(original))
        with pytest.raises(OperationalError):
            stale.connect()
    finally:
        assert create_app_role(platform_settings(original, owner)) == "updated"


@pytest.mark.integration
def test_statement_timeouts(platform_db):
    query = text("SELECT current_setting('statement_timeout')")
    with platform_db.app.connect() as connection:
        assert connection.execute(query).scalar() == "15s"
    with platform_db.owner.connect() as connection:
        assert connection.execute(query).scalar() == "0"
    short = create_db_engine(
        platform_settings(shown(platform_db.app_url), db_statement_timeout_seconds=1)
    )
    with short.connect() as connection, pytest.raises(OperationalError):
        connection.execute(text("SELECT pg_sleep(3)"))
    short.dispose()


@pytest.mark.integration
def test_migrations_ran_as_the_owner(platform_db):
    engine = create_migration_engine(platform_db.settings)
    assert {"bids", "documents", "alembic_version"} <= set(inspect(engine).get_table_names())
    with engine.connect() as connection:
        owners = connection.execute(
            text("SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'public'")
        ).scalars()
        assert list(owners) == [platform_db.owner_url.username]
