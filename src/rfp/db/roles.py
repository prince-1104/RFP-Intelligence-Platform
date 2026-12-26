"""Restricted database role for the running app.

PostgreSQL superusers ignore row-level security, so the API and workers must connect with a
role that can read and write rows but cannot change tables or bypass policies. Migrations keep
using the owner role.
"""

import logging

import psycopg
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import SQLAlchemyError

from rfp.core.config import Settings
from rfp.core.logging import log_event

logger = logging.getLogger("rfp.db.roles")


class DatabaseRoleError(RuntimeError):
    """Safe code and message. Never carries a URL, user name or password."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def create_app_role(settings: Settings) -> str:
    """Create or update the role named in DATABASE_URL and grant row access only.

    Connects with MIGRATION_DATABASE_URL. Safe to run on every deployment.
    """
    app = make_url(settings.database_url.get_secret_value())
    owner = make_url(settings.migration_url.get_secret_value())
    if not app.username or not app.password:
        raise DatabaseRoleError(
            "app_role_credentials_missing", "DATABASE_URL needs the app role's name and password"
        )
    if app.username == owner.username:
        # Continuing would strip the owner of its own superuser right.
        raise DatabaseRoleError(
            "app_role_is_owner",
            "DATABASE_URL and MIGRATION_DATABASE_URL use the same role. Point DATABASE_URL at a "
            "separate app role, for example rfp_app, and keep the owner in MIGRATION_DATABASE_URL",
        )
    if app.database != owner.database:
        raise DatabaseRoleError(
            "database_mismatch",
            "DATABASE_URL and MIGRATION_DATABASE_URL must name the same database",
        )
    role = sql.Identifier(app.username)
    conninfo = owner.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(conninfo, connect_timeout=10) as connection:
        # Hash on the client, so the password never reaches the server log.
        hashed = connection.pgconn.encrypt_password(
            str(app.password).encode(), app.username.encode(), b"scram-sha-256"
        ).decode()
        exists = connection.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", (app.username,)
        ).fetchone()
        connection.execute(
            sql.SQL(
                "{action} ROLE {role} WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE "
                "NOREPLICATION PASSWORD {password}"
            ).format(
                action=sql.SQL("ALTER" if exists else "CREATE"),
                role=role,
                password=sql.Literal(hashed),
            )
        )
        for statement in (
            "GRANT CONNECT ON DATABASE {database} TO {role}",
            "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
            "REVOKE CREATE ON SCHEMA public FROM {role}",
            "GRANT USAGE ON SCHEMA public TO {role}",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}",
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}",
            # Tables that later migrations create as the owner get the same rights.
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role}",
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {role}",
        ):
            connection.execute(
                sql.SQL(statement).format(database=sql.Identifier(app.database or ""), role=role)
            )
        # The grants above cover every table and run on every deployment, also after migration 0005.
        if connection.execute("SELECT to_regclass('public.audit_log')").fetchone() != (None,):
            connection.execute(
                sql.SQL("REVOKE UPDATE, DELETE ON public.audit_log FROM {role}").format(role=role)
            )
    return "updated" if exists else "created"


def role_bypasses_row_security(engine: Engine) -> bool:
    """True if the connected role, or a role it can switch to, ignores row-level security."""
    with engine.connect() as connection:
        return bool(
            connection.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_roles WHERE (rolsuper OR rolbypassrls) "
                    "AND pg_has_role(current_user, oid, 'MEMBER'))"
                )
            ).scalar()
        )


def check_app_role(settings: Settings, engine: Engine) -> None:
    """Refuse an unsafe role in prod, where an unanswered check also counts as unsafe."""
    if settings.app_env == "test":
        return
    try:
        unsafe = role_bypasses_row_security(engine)
    except SQLAlchemyError:
        if settings.app_env == "prod":
            raise DatabaseRoleError(
                "database_role_unverified", "The database role could not be checked at startup"
            ) from None
        return
    if not unsafe:
        return
    if settings.app_env == "prod":
        raise DatabaseRoleError(
            "database_role_unsafe",
            "The app is connected with a role that ignores row-level security",
        )
    log_event(logger, "database_role_bypasses_row_security", logging.WARNING)
