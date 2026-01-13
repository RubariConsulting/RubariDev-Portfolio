# backend/churchops/access_control/access_control.py
"""
Permission checks for ChurchOps routes.

This module previously used the PERMISSIONS dict loaded in
backend/churchops/access_control/__init__.py.

With multi-tenancy, permissions must be tenant-aware:
- First try: backend/instance/tenants/<tenant>/permissions.json
- Fallback: backend/churchops/access_control/permissions.json
- Final fallback: PERMISSIONS imported from churchops.access_control (if available)

Structure of permissions JSON (simplified):

{
  "roles": {
    "admin": {
      "collections": {"view": true, "edit": true},
      ...
    },
    "pastor": { ... }
  },
  "departments": {
    "ushering": {
      "attendance": {"view": true, "edit": true},
      "collections": {"view": true, "edit": true},
      ...
    },
    "finance": { ... }
  }
}
"""

from __future__ import annotations

import json
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from flask import abort, g, request, session
from flask_login import current_user

# Prefer unified permission engine
try:
    from churchops.access_control.permissions import permission_required as _permission_required  # type: ignore
except Exception:  # pragma: no cover
    _permission_required = None  # type: ignore


# Keep legacy global PERMISSIONS as last-resort fallback
try:
    # churchops/access_control/__init__.py typically defines PERMISSIONS
    from churchops.access_control import PERMISSIONS as LEGACY_PERMISSIONS  # type: ignore
except Exception:
    LEGACY_PERMISSIONS: Dict[str, Any] = {}


# -----------------------------
# Tenant-aware permissions loader
# -----------------------------

# Cache by tenant -> (mtime_ns, data)
_PERMS_CACHE: Dict[str, Tuple[int, Dict[str, Any]]] = {}


def _here() -> Path:
    return Path(__file__).resolve()


def _backend_dir() -> Path:
    # .../backend/churchops/access_control/access_control.py -> parents[2] == backend
    return _here().parents[2]


def _instance_dir() -> Path:
    return _backend_dir() / "instance"


def _tenant_base_dir() -> Path:
    return _instance_dir() / "tenants"


def _global_permissions_file() -> Path:
    # backend/churchops/access_control/permissions.json
    return _here().parent / "permissions.json"


def _safe_slug(v: Any) -> str:
    s = (str(v) if v is not None else "").strip()
    return s


def _active_tenant_slug() -> Optional[str]:
    """
    Resolve active tenant in a request-scoped way.

    Priority order (IMPORTANT):
      1) flask.g (if a before_request sets it)
      2) session (if tenant switcher stores it)
      3) request headers / query params (optional)
      4) current_user (only as last resort)
    """
    # 1) flask.g
    for key in ("tenant", "active_tenant", "tenant_slug", "tenant_id"):
        try:
            val = getattr(g, key, None)
            if val:
                s = _safe_slug(val)
                if s:
                    return s
        except Exception:
            pass

    # 2) session
    for key in ("tenant", "active_tenant", "tenant_slug", "tenant_id"):
        try:
            val = session.get(key)
            if val:
                s = _safe_slug(val)
                if s:
                    return s
        except Exception:
            pass

    # 3) headers / query param (optional)
    try:
        hdr = request.headers.get("X-ChurchOps-Tenant") or request.headers.get("X-Tenant")
        if hdr:
            s = _safe_slug(hdr)
            if s:
                return s
    except Exception:
        pass

    try:
        q = request.args.get("tenant") or request.args.get("tenant_slug")
        if q:
            s = _safe_slug(q)
            if s:
                return s
    except Exception:
        pass

    # 4) current_user (last resort)
    for attr in ("tenant", "tenant_slug", "tenant_id"):
        try:
            val = getattr(current_user, attr, None)
            if val:
                s = _safe_slug(val)
                if s:
                    return s
        except Exception:
            pass

    return None


def _load_permissions_file(path: Path) -> Dict[str, Any]:
    try:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _permissions_for_request() -> Dict[str, Any]:
    """
    Return the correct permissions dict for the active tenant.
    """
    tenant = _active_tenant_slug()

    # Try tenant file first
    if tenant:
        tfile = _tenant_base_dir() / tenant / "permissions.json"
        try:
            if tfile.exists():
                mtime = tfile.stat().st_mtime_ns
                cached = _PERMS_CACHE.get(tenant)
                if cached and cached[0] == mtime:
                    return cached[1]
                data = _load_permissions_file(tfile)
                _PERMS_CACHE[tenant] = (mtime, data)
                return data
        except Exception:
            pass

    # Fallback to global permissions.json
    gfile = _global_permissions_file()
    try:
        if gfile.exists():
            mtime = gfile.stat().st_mtime_ns
            cached = _PERMS_CACHE.get("__global__")
            if cached and cached[0] == mtime:
                return cached[1]
            data = _load_permissions_file(gfile)
            _PERMS_CACHE["__global__"] = (mtime, data)
            return data
    except Exception:
        pass

    # Final fallback to legacy imported PERMISSIONS
    return LEGACY_PERMISSIONS or {}


# ---------- helpers ----------

def _normalize_dept(dept: str) -> str:
    """
    Convert various department spellings into normalized keys.

    Examples:
      "Ushering", "ushering ", "Ushering Dept"   -> "ushering"
      "Finance", "Finance Dept"                  -> "finance"
      "House Fellowship", "House-Fellowship"     -> "house_fellowship"
    """
    if not dept:
        return ""

    dept = dept.strip().lower()

    # normalize known departments
    if dept.startswith("finance"):
        return "finance"
    if dept.startswith("usher"):
        return "ushering"
    if "house" in dept and "fellow" in dept:
        return "house_fellowship"

    # fallback – use raw lowercased dept string
    return dept


def _is_super_admin(role: str) -> bool:
    """
    Super admin bypass.
    Recognizes either role == "super_admin" or common boolean flags on current_user.
    """
    try:
        return (
            (role or "").strip().lower() == "super_admin"
            or bool(getattr(current_user, "is_super_admin", False))
            or bool(getattr(current_user, "is_superuser", False))
            or bool(getattr(current_user, "is_super", False))
        )
    except Exception:
        return (role or "").strip().lower() == "super_admin"


def _check_role_permission(role: str, feature: str, action: str, perms: Dict[str, Any]) -> bool:
    """
    Check permission at the role level (perms["roles"][role][feature][action]).
    Returns True if explicitly allowed; False otherwise.
    """
    if not role:
        return False

    role = role.strip().lower()
    roles_conf = perms.get("roles", {}) if isinstance(perms, dict) else {}
    role_conf = roles_conf.get(role, {}) if isinstance(roles_conf, dict) else {}
    feature_conf = role_conf.get(feature, {}) if isinstance(role_conf, dict) else {}

    value = feature_conf.get(action) if isinstance(feature_conf, dict) else None
    return bool(value)


def _check_department_permission(dept: str, feature: str, action: str, perms: Dict[str, Any]) -> bool:
    """
    Check permission at the department level
    (perms["departments"][normalized_dept][feature][action]).
    """
    if not dept:
        return False

    norm = _normalize_dept(dept)
    depts_conf = perms.get("departments", {}) if isinstance(perms, dict) else {}
    dept_conf = depts_conf.get(norm, {}) if isinstance(depts_conf, dict) else {}
    feature_conf = dept_conf.get(feature, {}) if isinstance(dept_conf, dict) else {}

    value = feature_conf.get(action) if isinstance(feature_conf, dict) else None
    return bool(value)


# ---------- decorator ----------

def permission_required(feature: str, action: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Route decorator.

    Delegates to churchops.access_control.permissions.permission_required (DB-first + JSON fallback).
    Falls back to legacy JSON logic if that import is unavailable.
    """
    if _permission_required is not None:
        return _permission_required(feature, action)

    # Legacy fallback (JSON-only)
    def decorator(view_func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view_func)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            if not current_user.is_authenticated:
                abort(403)

            role = getattr(current_user, "role", "") or ""
            dept = getattr(current_user, "department", "") or ""

            # 0. Super Admin bypass: allow everything
            if _is_super_admin(role):
                return view_func(*args, **kwargs)

            perms = _permissions_for_request()

            # 1. Role-based permission
            if _check_role_permission(role, feature, action, perms):
                return view_func(*args, **kwargs)

            # 2. Department-based permission
            if _check_department_permission(dept, feature, action, perms):
                return view_func(*args, **kwargs)

            abort(403)

        return wrapped

    return decorator
