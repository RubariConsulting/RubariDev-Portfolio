# backend/churchops/access_control/permissions.py
"""
Tenant-aware permission checks for ChurchOps.

Tenant file:
  backend/instance/tenants/<tenant>/permissions.json

Fallback (legacy shared file):
  backend/churchops/access_control/permissions.json

Supports BOTH permission JSON shapes:

A) New (recommended):
{
  "roles": {
    "admin": { "collections": {"view": true, "edit": true}, ... },
    ...
  },
  "departments": {
    "finance": { "collections": {"view": true, "edit": true}, ... },
    ...
  }
}

B) Legacy (older ChurchOps):
{
  "admin": { "collections": {"view": true, "edit": true}, ... },
  "finance": { "collections": {"view": true, "edit": true}, ... }
}

Exports:
- has_permission(role, dept, feature, action) -> bool    (layout.py expects this)
- has_permission(user, feature, action) -> bool         (also supported)
- permission_required(feature, action) -> decorator
"""

from __future__ import annotations

import json
import os
import re
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from flask import abort, g, has_request_context, request, session
from flask_login import current_user

# -----------------------------
# Paths / tenant resolution
# -----------------------------

HERE = Path(__file__).resolve()
# .../backend/churchops/access_control/permissions.py -> parents[2] == .../backend
BACKEND_DIR = HERE.parents[2]
TENANTS_ROOT = BACKEND_DIR / "instance" / "tenants"
LEGACY_PERMS_FILE = HERE.with_name("permissions.json")

# -----------------------------
# Optional DB-backed RBAC (SQLite)
# -----------------------------
try:
    from churchops.models import db, Tenant, Role, Department, PermissionRule  # type: ignore
except Exception:  # pragma: no cover
    db = None  # type: ignore
    Tenant = None  # type: ignore
    Role = None  # type: ignore
    Department = None  # type: ignore
    PermissionRule = None  # type: ignore

DEFAULT_TENANT = (os.environ.get("CHURCHOPS_DEFAULT_TENANT") or "demo").strip() or "demo"
DB_STRICT = (os.environ.get("CHURCHOPS_PERMS_DB_STRICT") or "0").strip().lower() in {"1", "true", "yes", "on"}


def _slug(v: Any) -> str:
    """
    Normalize tenant identifiers into safe folder slugs.

    Notes:
      - Prefer real slugs like "demo" or "rccg-por".
      - If a numeric tenant_id is passed (e.g., 1), we ignore it to avoid
        accidentally falling back to the default tenant and causing cross-tenant reads.
      - If a Tenant object is passed, we use its .slug when available.
    """
    try:
        if v is None:
            return ""
        if hasattr(v, "slug"):
            v = getattr(v, "slug", "")
    except Exception:
        pass

    s = (str(v) if v is not None else "").strip().lower()
    if not s:
        return ""

    # Ignore pure numeric values (likely tenant_id, not slug)
    if s.isdigit():
        return ""

    out: list[str] = []
    for ch in s:
        if ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch in ("-", "_"):
            out.append(ch)
        else:
            out.append("-")

    slug = "".join(out)
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    return slug


def _tenant_from_user() -> str:
    """
    Determine tenant slug from the authenticated user, if possible.

    IMPORTANT:
      We DO NOT use tenant_id as a fallback, because tenant folders are slug-based.
    """
    try:
        if not getattr(current_user, "is_authenticated", False):
            return ""
        # Prefer relationship object with .slug
        t_obj = getattr(current_user, "tenant", None)
        if t_obj is not None and hasattr(t_obj, "slug"):
            s = _slug(getattr(t_obj, "slug", ""))
            if s:
                return s

        # Then try common slug-like attributes
        for attr in (
            "tenant_slug",
            "org_slug",
            "church_slug",
            "tenant",  # may be a plain string in some setups
            "org",
            "church",
        ):
            val = getattr(current_user, attr, None)
            s = _slug(val)
            if s:
                return s
    except Exception:
        pass
    return ""


def _tenant_from_request() -> str:
    if not has_request_context():
        return ""

    # g
    try:
        val = getattr(g, "active_tenant", None) or getattr(g, "tenant", None) or getattr(g, "tenant_slug", None)
        if val:
            return _slug(val)
    except Exception:
        pass

    # session
    try:
        for key in ("tenant", "tenant_id", "tenant_slug", "active_tenant", "org", "org_slug"):
            val = session.get(key)
            if val:
                return _slug(val)
    except Exception:
        pass

    # querystring
    try:
        for key in ("tenant", "tenant_id", "tenant_slug", "org", "org_slug"):
            val = request.args.get(key)
            if val:
                return _slug(val)
    except Exception:
        pass

    # headers
    try:
        for key in ("X-Tenant", "X-Tenant-Id", "X-Tenant-Slug", "X-Org", "X-Org-Slug"):
            val = request.headers.get(key)
            if val:
                return _slug(val)
    except Exception:
        pass

    return ""


def current_tenant() -> str:
    t = _tenant_from_user()
    if t:
        return t
    t = _tenant_from_request()
    if t:
        return t
    return DEFAULT_TENANT


def tenant_dir(tenant: Optional[str] = None) -> Path:
    t = _slug(tenant) if tenant else current_tenant()
    return TENANTS_ROOT / (t or DEFAULT_TENANT)


def tenant_permissions_file(tenant: Optional[str] = None) -> Path:
    tfile = tenant_dir(tenant) / "permissions.json"
    return tfile if tfile.exists() else LEGACY_PERMS_FILE


# -----------------------------
# Permissions load/cache
# -----------------------------

# Cache per file path + mtime
_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def _load_json_dict(path: Path) -> Dict[str, Any]:
    try:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_permissions(tenant: Optional[str] = None) -> Dict[str, Any]:
    path = tenant_permissions_file(tenant)
    key = str(path)

    try:
        mtime = path.stat().st_mtime if path.exists() else 0.0
    except Exception:
        mtime = 0.0

    cached = _CACHE.get(key)
    if cached and cached[0] == mtime:
        return cached[1]

    perms = _load_json_dict(path)
    _CACHE[key] = (mtime, perms)
    return perms


# -----------------------------
# DB helpers
# -----------------------------

def _db_tenant_id_from_slug(slug: str) -> Optional[int]:
    if Tenant is None:
        return None
    s = _slug(slug)
    if not s:
        return None
    try:
        row = Tenant.query.filter_by(slug=s).first()
        return int(row.id) if row else None
    except Exception:
        return None


def _db_tenant_id_for_request(tenant: Optional[str] = None, user: Any = None) -> Optional[int]:
    # explicit slug wins
    if tenant:
        tid = _db_tenant_id_from_slug(tenant)
        if tid is not None:
            return tid

    # g.tenant_db_id
    if has_request_context():
        try:
            tid = getattr(g, "tenant_db_id", None)
            if tid is not None:
                return int(tid)
        except Exception:
            pass

    # user.tenant_id is already DB id (nullable for global users)
    try:
        if user is not None:
            tid = getattr(user, "tenant_id", None)
            if tid is not None:
                return int(tid)
    except Exception:
        pass

    # slug derived from request/user
    try:
        s = tenant or current_tenant()
        if s:
            return _db_tenant_id_from_slug(s)
    except Exception:
        pass

    return None


def _db_role_ids_for_user(user: Any, tenant_id: int) -> list[int]:
    ids: list[int] = []

    # multi-role relationship (preferred)
    try:
        roles = getattr(user, "roles", None)
        if roles:
            for r in roles:
                rid = getattr(r, "id", None)
                if rid is not None:
                    ids.append(int(rid))
    except Exception:
        pass

    # primary role_id FK
    try:
        rid = getattr(user, "role_id", None)
        if rid is not None:
            ids.append(int(rid))
    except Exception:
        pass

    # fallback: map role string to Role row (best-effort)
    try:
        rkey = (getattr(user, "role", "") or "").strip().lower()
        if rkey and Role is not None:
            q = Role.query.filter_by(tenant_id=int(tenant_id))
            row = None
            if hasattr(Role, "key"):
                try:
                    row = q.filter_by(key=rkey).first()
                except Exception:
                    row = None
            if row is None and hasattr(Role, "name"):
                # names often stored like "Admin", "Owner" etc.
                try:
                    row = q.filter_by(name=rkey).first() or q.filter_by(name=rkey.title()).first()
                except Exception:
                    row = None
            if row and getattr(row, "id", None) is not None:
                ids.append(int(row.id))
    except Exception:
        pass

    # unique preserve order
    out: list[int] = []
    seen: set[int] = set()
    for rid in ids:
        if rid not in seen:
            seen.add(rid)
            out.append(rid)
    return out


def _db_department_id_for_user(user: Any, tenant_id: int) -> Optional[int]:
    # department_id FK
    try:
        did = getattr(user, "department_id", None)
        if did is not None:
            return int(did)
    except Exception:
        pass

    # map department string to Department row (best-effort)
    try:
        dkey = _normalize_dept((getattr(user, "department", "") or "").strip())
        if dkey and Department is not None:
            q = Department.query.filter_by(tenant_id=int(tenant_id))
            row = None
            if hasattr(Department, "key"):
                try:
                    row = q.filter_by(key=dkey).first()
                except Exception:
                    row = None
            if row is None and hasattr(Department, "name"):
                try:
                    row = q.filter_by(name=dkey).first() or q.filter_by(name=dkey.title()).first()
                except Exception:
                    row = None
            if row and getattr(row, "id", None) is not None:
                return int(row.id)
    except Exception:
        pass

    return None


def _db_decide_permission(user: Any, feature: str, action: str, tenant: Optional[str] = None) -> Optional[bool]:
    """
    Return:
      True/False -> DB had matching rules (or user is super admin)
      None       -> DB not available or no matching rules (caller may fallback unless DB_STRICT)
    """
    if PermissionRule is None or db is None:
        return None

    try:
        if not getattr(user, "is_authenticated", False):
            return None
    except Exception:
        return None

    # super admin bypass
    if _is_super_admin_user(user):
        return True

    tenant_id = _db_tenant_id_for_request(tenant=tenant, user=user)
    if tenant_id is None:
        return False if DB_STRICT else None

    feature_s = str(feature or "")
    action_s = str(action or "")
    if not feature_s or not action_s:
        return False if DB_STRICT else None

    role_ids = _db_role_ids_for_user(user, int(tenant_id))
    dept_id = _db_department_id_for_user(user, int(tenant_id))

    rows: list[Any] = []
    try:
        if role_ids:
            rows.extend(
                PermissionRule.query.filter(
                    PermissionRule.tenant_id == int(tenant_id),
                    PermissionRule.feature == feature_s,
                    PermissionRule.action == action_s,
                    PermissionRule.role_id.in_(role_ids),
                ).all()
            )
    except Exception:
        # ignore role query failures (fallback may still work)
        pass

    try:
        if dept_id is not None:
            rows.extend(
                PermissionRule.query.filter_by(
                    tenant_id=int(tenant_id),
                    department_id=int(dept_id),
                    feature=feature_s,
                    action=action_s,
                ).all()
            )
    except Exception:
        pass

    if not rows:
        return False if DB_STRICT else None

    # UNION semantics: any allow -> allow; else deny (explicit rules exist)
    if any(bool(getattr(r, "allowed", False)) for r in rows):
        return True
    return False


# -----------------------------
# Permission evaluation helpers (legacy JSON)
# -----------------------------

def _normalize_dept(dept: str) -> str:
    if not dept:
        return ""

    d = dept.strip().lower()

    if d.startswith("finance"):
        return "finance"
    if d.startswith("usher"):
        return "ushering"
    if "house" in d and "fellow" in d:
        return "house_fellowship"

    return d


def _is_super_admin_role(role: str) -> bool:
    r = (role or "").strip().lower()
    return r == "super_admin"


def _is_super_admin_user(user: Any) -> bool:
    try:
        role = (getattr(user, "role", "") or "").strip().lower()
        return (
            role == "super_admin"
            or bool(getattr(user, "is_super_admin", False))
            or bool(getattr(user, "is_superuser", False))
            or bool(getattr(user, "is_super", False))
        )
    except Exception:
        return False


def _get_role_conf(perms: Dict[str, Any], role: str) -> Dict[str, Any]:
    r = (role or "").strip().lower()
    if not r:
        return {}
    roles = perms.get("roles")
    if isinstance(roles, dict) and isinstance(roles.get(r), dict):
        return roles.get(r, {})
    conf = perms.get(r)
    return conf if isinstance(conf, dict) else {}


def _get_dept_conf(perms: Dict[str, Any], dept: str) -> Dict[str, Any]:
    d = _normalize_dept(dept)
    if not d:
        return {}
    depts = perms.get("departments")
    if isinstance(depts, dict) and isinstance(depts.get(d), dict):
        return depts.get(d, {})
    conf = perms.get(d)
    return conf if isinstance(conf, dict) else {}


def _allowed(conf: Dict[str, Any], feature: str, action: str) -> bool:
    fconf = conf.get(feature)
    if not isinstance(fconf, dict):
        return False
    return bool(fconf.get(action))


def _has_permission_by_strings(role: str, dept: str, feature: str, action: str, tenant: Optional[str] = None) -> bool:
    # Super admin bypass (role string)
    if _is_super_admin_role(role):
        return True

    perms = get_permissions(tenant)

    role_conf = _get_role_conf(perms, role)
    if _allowed(role_conf, feature, action):
        return True

    dept_conf = _get_dept_conf(perms, dept)
    if _allowed(dept_conf, feature, action):
        return True

    return False


def _has_permission_by_user(user: Any, feature: str, action: str, tenant: Optional[str] = None) -> bool:
    try:
        if not getattr(user, "is_authenticated", False):
            return False
    except Exception:
        return False

    if _is_super_admin_user(user):
        return True

    role = (getattr(user, "role", "") or "").strip().lower()
    dept = (getattr(user, "department", "") or "").strip()

    return _has_permission_by_strings(role, dept, feature, action, tenant=tenant)


# -----------------------------
# Public API (BACKWARD COMPAT)
# -----------------------------

def has_permission(*args: Any, tenant: Optional[str] = None) -> bool:
    """
    Backward-compatible dispatcher.

    Supports:
      has_permission(role, dept, feature, action)         # what layout.py uses
      has_permission(user, feature, action)               # convenient in routes

    NEW behavior:
      - If DB RBAC (permission_rules) is available and there is an explicit rule,
        it becomes the source of truth.
      - If no DB rule exists, we fall back to tenant/legacy JSON unless DB_STRICT is enabled.
    """
    # has_permission(role, dept, feature, action)
    if len(args) == 4:
        role, dept, feature, action = args
        feature_s = str(feature or "")
        action_s = str(action or "")

        # DB-first when we have an authenticated current_user (tenant-scoped nav)
        try:
            if getattr(current_user, "is_authenticated", False):
                db_decision = _db_decide_permission(current_user, feature_s, action_s, tenant=tenant)
                if db_decision is not None:
                    return bool(db_decision)
        except Exception:
            # ignore and continue to legacy fallback
            pass

        # Legacy JSON fallback (role/dept strings)
        return _has_permission_by_strings(
            str(role or ""),
            str(dept or ""),
            feature_s,
            action_s,
            tenant=tenant,
        )

    # has_permission(user, feature, action)
    if len(args) == 3:
        user, feature, action = args
        feature_s = str(feature or "")
        action_s = str(action or "")

        # DB-first (works for both tenant users and super-admin tenant-view)
        try:
            db_decision = _db_decide_permission(user, feature_s, action_s, tenant=tenant)
            if db_decision is not None:
                return bool(db_decision)
        except Exception:
            pass

        # Legacy JSON fallback
        return _has_permission_by_user(user, feature_s, action_s, tenant=tenant)

    # Anything else is a misuse
    return False


def permission_required(feature: str, action: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(view_func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view_func)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            if not getattr(current_user, "is_authenticated", False):
                abort(403)

            if not has_permission(current_user, feature, action):
                abort(403)

            return view_func(*args, **kwargs)

        return wrapped

    return decorator
