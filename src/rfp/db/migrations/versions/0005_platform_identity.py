"""Tenants, users, memberships, login sessions, invitations and the audit log."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.engine import make_url

from rfp.core.config import get_settings

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

ROLES = ("tenant_admin", "bid_manager", "approver", "viewer")


def common_columns():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    ]


def choice(*values, name):
    return sa.Enum(*values, native_enum=False, create_constraint=True, name=name)


def make_audit_log_append_only():
    """The app role got full row access through default privileges. Take back what it must not have.

    create_app_role repeats this, because it grants row access again on every deployment.
    """
    if op.get_context().dialect.name != "postgresql":
        return
    role = make_url(get_settings().database_url.get_secret_value()).username or ""
    # One statement, so that `alembic upgrade --sql` also skips a role that does not exist.
    name = "'" + role.replace("'", "''").replace(":", r"\:") + "'"
    op.execute(
        f"""
        DO $body$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {name}) THEN
            EXECUTE format('REVOKE UPDATE, DELETE ON audit_log FROM %I', {name});
          END IF;
        END $body$
        """
    )


def upgrade():
    op.create_table(
        "tenants",
        *common_columns(),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column(
            "status",
            choice("active", "suspended", name="tenant_status"),
            nullable=False,
            server_default="active",
        ),
        sa.Column("plan", sa.String(50)),
        sa.UniqueConstraint("slug", name="uq_tenants_slug"),
    )
    op.create_table(
        "users",
        *common_columns(),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column(
            "is_platform_admin", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "status",
            choice("active", "disabled", name="user_status"),
            nullable=False,
            server_default="active",
        ),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
    )
    op.create_table(
        "memberships",
        *common_columns(),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", choice(*ROLES, name="membership_role"), nullable=False),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_memberships_tenant_user"),
    )
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"])
    op.create_table(
        "auth_sessions",
        *common_columns(),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("active_tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_active_tenant_id", "auth_sessions", ["active_tenant_id"])
    op.create_table(
        "invitations",
        *common_columns(),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", choice(*ROLES, name="invitation_role"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("token_hash", name="uq_invitations_token_hash"),
        sa.CheckConstraint("email = lower(email)", name="ck_invitations_email_lower"),
    )
    op.create_index("ix_invitations_tenant_id", "invitations", ["tenant_id"])
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id")),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("object_type", sa.String(100)),
        sa.Column("object_id", sa.String(255)),
        sa.Column("details", sa.JSON()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_audit_log_tenant_created", "audit_log", ["tenant_id", "created_at"])
    make_audit_log_append_only()


def downgrade():
    for table in ("audit_log", "invitations", "auth_sessions", "memberships", "users", "tenants"):
        op.drop_table(table)
