# backend/churchops/models.py

from __future__ import annotations

from datetime import datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import deferred

db = SQLAlchemy()
# -------------------------------------------------------------------
# User ↔ Role (many-to-many)
# -------------------------------------------------------------------
# NOTE: Keep User.role (string) + User.role_id (FK) for backward compatibility.
# New multi-role assignments are stored in this association table.
user_roles = db.Table(
    "user_roles",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id"), primary_key=True),
)


# -------------------------------------------------------------------
# Tenancy + Roles
# -------------------------------------------------------------------

ROLE_SUPER_ADMIN = "super_admin"
ROLE_ADMIN = "admin"
ROLE_PASTOR = "pastor"
ROLE_HOD = "hod"
ROLE_MINISTER = "minister"
ROLE_VIEWER = "viewer"

ALLOWED_ROLES = (
    ROLE_SUPER_ADMIN,
    ROLE_ADMIN,
    ROLE_PASTOR,
    ROLE_HOD,
    ROLE_MINISTER,
    ROLE_VIEWER,
)


class Tenant(db.Model):
    __tablename__ = "tenants"

    id = db.Column(db.Integer, primary_key=True)

    # stable key like "demo" or "rccg-por"
    slug = db.Column(db.String(80), unique=True, nullable=False, index=True)
    name = db.Column(db.String(160), nullable=False)

    is_demo = db.Column(db.Boolean, nullable=False, default=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<Tenant {self.slug}>"


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        # per-tenant username uniqueness (super_admin can have tenant_id NULL)
        db.UniqueConstraint("tenant_id", "username", name="uq_user_tenant_username"),
    )

    id = db.Column(db.Integer, primary_key=True)

    # NULL tenant_id means "global" user (super_admin)
    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=True, index=True)
    tenant = db.relationship("Tenant", backref=db.backref("users", lazy=True))

    username = db.Column(db.String(80), nullable=False, index=True)

    # Optional: used for password reset emails (deferred to avoid loading by default)
    email = deferred(db.Column(db.String(160), nullable=True, index=True))

    password_hash = db.Column(db.String(255), nullable=False)

    # NOTE: Keep these string fields for backward compatibility.
    # Option B permissions will map these strings to Role/Department keys.
    role = db.Column(db.String(50), nullable=False, default=ROLE_ADMIN)
    department = db.Column(db.String(120))

    # Optional: future-proof link to Role/Department rows (non-breaking if unused).
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=True, index=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=True, index=True)

    # Multi-role assignments (tenant-scoped)
    roles = db.relationship(
        "Role",
        secondary=user_roles,
        lazy="select",
        backref=db.backref("users_multi", lazy="dynamic"),
    )

    # -----------------------------
    # Role helpers
    # -----------------------------
    @property
    def is_super_admin(self) -> bool:
        return (self.role or "").lower() == ROLE_SUPER_ADMIN

    @property
    def is_admin(self) -> bool:
        r = (self.role or "").lower()
        return r in (ROLE_ADMIN, ROLE_SUPER_ADMIN)

    @property
    def is_pastor(self) -> bool:
        return (self.role or "").lower() == ROLE_PASTOR

    @property
    def is_hod(self) -> bool:
        return (self.role or "").lower() == ROLE_HOD

    @property
    def is_minister(self) -> bool:
        return (self.role or "").lower() == ROLE_MINISTER

    @property
    def is_viewer(self) -> bool:
        return (self.role or "").lower() == ROLE_VIEWER

    # -----------------------------
    # Tenant scoping helpers
    # -----------------------------
    def can_access_tenant(self, tenant_id: int | None) -> bool:
        if self.is_super_admin:
            return True
        return self.tenant_id == tenant_id

    # -----------------------------
    # Department helpers (same behavior as before)
    # -----------------------------
    @property
    def is_finance_leader(self) -> bool:
        if not self.department:
            return False
        return (self.role or "").lower() in (ROLE_HOD, ROLE_MINISTER) and self.department.lower() == "finance"

    @property
    def is_ushering_leader(self) -> bool:
        if not self.department:
            return False
        return (self.role or "").lower() in (ROLE_HOD, ROLE_MINISTER) and self.department.lower() == "ushering"

    @property
    def is_house_fellowship_leader(self) -> bool:
        if not self.department:
            return False
        dept = self.department.lower()
        return (self.role or "").lower() in (ROLE_HOD, ROLE_MINISTER) and dept in (
            "house fellowship",
            "house-fellowship",
            "house_fellowship",
            "housefellowship",
        )

    def __repr__(self) -> str:
        return f"<User {self.username} tenant_id={self.tenant_id} role={self.role}>"


# -------------------------------------------------------------------
# Option B: DB-backed roles, departments, and permission rules
# -------------------------------------------------------------------


class Role(db.Model):
    """
    Tenant-scoped role catalog (editable by tenant admin via UI).
    """

    __tablename__ = "roles"
    __table_args__ = (
        db.UniqueConstraint("tenant_id", "key", name="uq_roles_tenant_key"),
    )

    id = db.Column(db.Integer, primary_key=True)

    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=False, index=True)
    tenant = db.relationship("Tenant", backref=db.backref("roles", lazy=True))

    # stable key used by access control (e.g., "admin", "pastor", "viewer")
    key = db.Column(db.String(80), nullable=False)
    name = db.Column(db.String(160), nullable=False)

    is_system = db.Column(db.Boolean, nullable=False, default=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<Role {self.key} tenant_id={self.tenant_id}>"


class Department(db.Model):
    """
    Tenant-scoped department catalog (editable by tenant admin via UI).
    """

    __tablename__ = "departments"
    __table_args__ = (
        db.UniqueConstraint("tenant_id", "key", name="uq_departments_tenant_key"),
    )

    id = db.Column(db.Integer, primary_key=True)

    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=False, index=True)
    tenant = db.relationship("Tenant", backref=db.backref("departments", lazy=True))

    # stable key used by access control (e.g., "finance", "ushering")
    key = db.Column(db.String(120), nullable=False)
    name = db.Column(db.String(200), nullable=False)

    is_system = db.Column(db.Boolean, nullable=False, default=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<Department {self.key} tenant_id={self.tenant_id}>"


class PermissionModule(db.Model):
    """Catalog of modules/features used by Access Control UI."""

    __tablename__ = "permission_modules"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(120), unique=True, nullable=False, index=True)  # e.g. "collections"
    label = db.Column(db.String(200), nullable=False)  # e.g. "Collections"
    group = db.Column(db.String(120), nullable=True)   # e.g. "Finance"
    sort_order = db.Column(db.Integer, nullable=False, default=100)
    is_enabled = db.Column(db.Boolean, nullable=False, default=True, server_default="1")
    group_name = db.Column(db.String(120), nullable=False, default="General", server_default="General")



    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<PermissionModule {self.key}>"


class PermissionAction(db.Model):
    """Catalog of actions used by Access Control UI."""

    __tablename__ = "permission_actions"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False, index=True)   # e.g. "view"
    label = db.Column(db.String(160), nullable=False)  # e.g. "View"
    sort_order = db.Column(db.Integer, nullable=False, default=100)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<PermissionAction {self.key}>"

class PermissionRule(db.Model):
    """
    Tenant-scoped permission rules.

    A rule can target:
      - a role (role_id)
      - a department (department_id)
      - both (role+dept)
      - neither (reserved; not used by default)

    Access checks should evaluate:
      - super_admin bypass
      - role rules (role)
      - department rules (dept)
    """

    __tablename__ = "permission_rules"
    __table_args__ = (
        db.UniqueConstraint(
            "tenant_id",
            "role_id",
            "department_id",
            "feature",
            "action",
            name="uq_permrule_scope_feature_action",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)

    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=False, index=True)
    tenant = db.relationship("Tenant", backref=db.backref("permission_rules", lazy=True))

    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=True, index=True)
    role = db.relationship("Role", backref=db.backref("permission_rules", lazy=True))

    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=True, index=True)
    department = db.relationship("Department", backref=db.backref("permission_rules", lazy=True))

    # e.g., "collections", "attendance", "tasks", "programs"
    feature = db.Column(db.String(120), nullable=False, index=True)

    # e.g., "view", "edit", "create", "delete"
    action = db.Column(db.String(80), nullable=False, index=True)

    allowed = db.Column(db.Boolean, nullable=False, default=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return (
            f"<PermissionRule tenant_id={self.tenant_id} "
            f"feature={self.feature} action={self.action} allowed={self.allowed}>"
        )


# -------------------------------------------------------------------
# Password reset tokens (email-based reset flow)
# -------------------------------------------------------------------


class PasswordResetToken(db.Model):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        db.UniqueConstraint("selector", name="uq_password_reset_selector"),
        db.Index("ix_prt_user_created", "user_id", "created_at"),
        db.Index("ix_prt_tenant_created", "tenant_id", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)

    # Super admin has tenant_id NULL; tenant users have tenant_id set
    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=True, index=True)
    tenant = db.relationship("Tenant", backref=db.backref("password_reset_tokens", lazy=True))

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    user = db.relationship("User", backref=db.backref("password_reset_tokens", lazy=True))

    # Public identifier (looked up in DB). Safe to store in clear text.
    selector = db.Column(db.String(64), nullable=False)

    # Hash of the secret verifier (never store the raw token).
    token_hash = db.Column(db.String(255), nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    used_at = db.Column(db.DateTime, nullable=True, index=True)

    requested_ip = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)

    def is_used(self) -> bool:
        return self.used_at is not None

    def is_expired(self, now: datetime | None = None) -> bool:
        n = now or datetime.utcnow()
        return n >= self.expires_at

    def mark_used(self) -> None:
        self.used_at = datetime.utcnow()

    def __repr__(self) -> str:
        return f"<PasswordResetToken user_id={self.user_id} tenant_id={self.tenant_id} created_at={self.created_at}>"


class DemoRequest(db.Model):
    __tablename__ = "demo_requests"

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), nullable=False)

    church = db.Column(db.String(180), nullable=True)
    role = db.Column(db.String(120), nullable=True)
    message = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    ip = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)

    status = db.Column(db.String(40), default="new", nullable=False)  # new/contacted/closed

    def __repr__(self) -> str:
        return f"<DemoRequest {self.id} {self.email}>"