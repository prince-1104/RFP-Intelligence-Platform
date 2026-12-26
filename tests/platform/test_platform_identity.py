"""Tenants, users and the audit log: the rules the database itself must keep."""

import uuid
from datetime import UTC, datetime

import psycopg
import pytest
from alembic import command
from fastapi.testclient import TestClient
from platform_support import alembic_config, migration_settings, platform_settings
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from rfp.api.app import create_app
from rfp.core.errors import PlatformError
from rfp.db.platform_models import (
    AuditLog,
    AuthSession,
    Invitation,
    Membership,
    Role,
    Tenant,
    TenantStatus,
    User,
    UserStatus,
)
from rfp.db.roles import create_app_role
from rfp.tenancy.audit import record

TABLES = {"tenants", "users", "memberships", "auth_sessions", "invitations", "audit_log"}


def tenant() -> Tenant:
    return Tenant(name="Invented Medical", slug=uuid.uuid4().hex)


def user(**values) -> User:
    values = {"email": f"{uuid.uuid4().hex}@example.com", **values}
    return User(password_hash="not-a-hash", full_name="Invented Person", **values)


def audit_rights(platform_db) -> dict[str, bool]:
    query = text("SELECT has_table_privilege('audit_log', :right)")
    with platform_db.app.connect() as connection:
        return {
            right: bool(connection.execute(query, {"right": right}).scalar())
            for right in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")
        }


APPEND_ONLY = {
    "SELECT": True,
    "INSERT": True,
    "UPDATE": False,
    "DELETE": False,
    "TRUNCATE": False,
}


@pytest.mark.integration
def test_upgrade_downgrade_upgrade(platform_db):
    config = alembic_config()
    with migration_settings(platform_db.settings):
        command.check(config)
        try:
            command.downgrade(config, "0004")
            left = set(inspect(platform_db.owner).get_table_names())
            assert "bids" in left and not TABLES & left
        finally:
            command.upgrade(config, "head")
        assert set(inspect(platform_db.owner).get_table_names()) >= TABLES
        command.check(config)
    assert audit_rights(platform_db) == APPEND_ONLY


@pytest.mark.integration
def test_upgrade_skips_a_role_that_does_not_exist(platform_db):
    config = alembic_config()
    missing = platform_db.app_url.set(username="it's:missing%")
    settings = platform_settings(
        missing.render_as_string(hide_password=False),
        platform_db.owner_url.render_as_string(hide_password=False),
    )
    try:
        with migration_settings(settings):
            command.downgrade(config, "0004")
            command.upgrade(config, "head")
        assert set(inspect(platform_db.owner).get_table_names()) >= TABLES
    finally:
        # The revoke was skipped, so restore the real role's rights for the other tests.
        create_app_role(platform_db.settings)
    assert audit_rights(platform_db) == APPEND_ONLY


@pytest.mark.integration
def test_defaults_and_all_tables_from_the_app_role(platform_db):
    now = datetime.now(UTC)
    with Session(platform_db.app) as session:
        company, person = tenant(), user()
        session.add_all([company, person])
        session.flush()
        ids = {"tenant_id": company.id, "user_id": person.id}
        login = AuthSession(
            token_hash=uuid.uuid4().hex,
            user_id=person.id,
            active_tenant_id=company.id,
            expires_at=now,
        )
        invited = Invitation(
            tenant_id=company.id,
            email="new@example.com",
            role=Role.viewer,
            token_hash=uuid.uuid4().hex,
            expires_at=now,
        )
        session.add_all([Membership(role=Role.approver, **ids), login, invited])
        session.commit()
        assert company.status is TenantStatus.active and person.status is UserStatus.active
        assert person.is_platform_admin is False
        assert login.last_seen_at and login.revoked_at is None and invited.accepted_at is None
        assert session.scalars(select(Membership.role).filter_by(**ids)).one() is Role.approver


@pytest.mark.integration
def test_email_is_unique_and_lower_case(platform_db):
    email = f"{uuid.uuid4().hex}@example.com"
    with Session(platform_db.app) as session:
        session.add(user(email=email))
        session.commit()
        session.add(user(email=email))
        with pytest.raises(IntegrityError, match="uq_users_email"):
            session.commit()
        session.rollback()
        session.add(user(email=email.replace("example", "Example")))
        with pytest.raises(IntegrityError, match="ck_users_email_lower"):
            session.commit()
        session.rollback()
        company = tenant()
        session.add(company)
        session.flush()
        session.add(
            Invitation(
                tenant_id=company.id,
                email="New@example.com",
                role=Role.viewer,
                token_hash=uuid.uuid4().hex,
                expires_at=datetime.now(UTC),
            )
        )
        with pytest.raises(IntegrityError, match="ck_invitations_email_lower"):
            session.commit()


@pytest.mark.integration
def test_one_membership_per_user_and_tenant(platform_db):
    with Session(platform_db.app) as session:
        first, second, person = tenant(), tenant(), user()
        session.add_all([first, second, person])
        session.flush()
        for company in (first, second):
            session.add(Membership(tenant_id=company.id, user_id=person.id, role=Role.viewer))
        session.commit()
        session.add(Membership(tenant_id=first.id, user_id=person.id, role=Role.approver))
        with pytest.raises(IntegrityError, match="uq_memberships_tenant_user"):
            session.commit()


@pytest.mark.integration
@pytest.mark.parametrize(
    "statement,constraint",
    [
        ("UPDATE tenants SET status = 'closed'", "tenant_status"),
        ("UPDATE users SET status = 'closed'", "user_status"),
        ("UPDATE memberships SET role = 'owner'", "membership_role"),
        ("UPDATE invitations SET role = 'owner'", "invitation_role"),
    ],
)
def test_unknown_status_and_role_are_refused(platform_db, statement, constraint):
    with Session(platform_db.app) as session:
        company, person = tenant(), user()
        session.add_all([company, person])
        session.flush()
        session.add_all(
            [
                Membership(tenant_id=company.id, user_id=person.id, role=Role.viewer),
                Invitation(
                    tenant_id=company.id,
                    email="new@example.com",
                    role=Role.viewer,
                    token_hash=uuid.uuid4().hex,
                    expires_at=datetime.now(UTC),
                ),
            ]
        )
        session.flush()
        with pytest.raises(IntegrityError, match=constraint):
            session.execute(text(statement))


@pytest.mark.integration
@pytest.mark.parametrize(
    "statement", ["UPDATE audit_log SET action = 'changed'", "DELETE FROM audit_log"]
)
def test_app_role_adds_and_reads_audit_rows_but_cannot_change_them(platform_db, statement):
    with Session(platform_db.app) as session:
        row = record(
            session, "tenant.suspended", tenant_id=None, user_id=None, details={"reason": "test"}
        )
        session.commit()
        saved = session.get_one(AuditLog, row.id)
        assert saved.created_at and saved.details == {"reason": "test"}
    with platform_db.app.connect() as connection, pytest.raises(ProgrammingError) as error:
        connection.execute(text(statement))
    assert isinstance(error.value.orig, psycopg.errors.InsufficientPrivilege)


@pytest.mark.integration
def test_role_setup_on_the_next_deployment_keeps_the_audit_log_append_only(platform_db):
    # Compose runs create-app-role before every migration, and it grants rights on all tables.
    assert create_app_role(platform_db.settings) == "updated"
    assert audit_rights(platform_db) == APPEND_ONLY


@pytest.mark.parametrize(
    "details",
    [
        {"password": "x"},
        {"Password": "x"},
        {"password_hash": "x"},
        {"token": "x"},
        {"accessToken": "x"},
        {"client-secret": "x"},
        {"API_KEY": "x"},
        {"pan": "x"},
        {"PANNumber": "x"},
        {"gstin": "x"},
        {"changes": [{"company": {"gstin_no": "x"}}]},
    ],
)
def test_record_refuses_secret_keys_at_any_depth(details):
    with Session() as session:
        with pytest.raises(ValueError, match="Audit details must not contain") as error:
            record(session, "test", tenant_id=None, user_id=None, details=details)
        assert not session.new
    assert "x" not in str(error.value).split(":")[1]


def test_record_accepts_ordinary_details():
    details = {"company": "a", "panel": 1, "role": {"old": "viewer", "new": "approver"}}
    with Session() as session:
        row = record(session, "member.updated", tenant_id=None, user_id=None, details=details)
        assert row.details == details and row in session.new


def test_platform_error_uses_the_error_envelope(settings):
    app = create_app(settings, {})

    @app.get("/refused")
    def refused():
        raise PlatformError("last_tenant_admin", "Keep at least one admin", 409)

    with TestClient(app) as client:
        response = client.get("/refused", headers={"X-Request-ID": "abc"})
    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "last_tenant_admin",
            "message": "Keep at least one admin",
            "request_id": "abc",
        }
    }
