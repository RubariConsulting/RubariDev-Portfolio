# backend/churchops/__init__.py

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List
from datetime import datetime

from flask import (
    Flask,
    abort,
    g,
    has_request_context,
    redirect,
    request,
    session,
    url_for,
)
from flask_login import LoginManager, current_user
from flask_wtf import CSRFProtect
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix

from churchops.i18n import SUPPORTED as I18N_SUPPORTED
from churchops.i18n import t as _t_core
from churchops.layout import build_nav
from .models import Tenant, User, PermissionAction, PermissionModule, db

# -------------------------------------------------------------------
# Login manager
# -------------------------------------------------------------------

login_manager = LoginManager()
login_manager.login_view = "auth.login"


@login_manager.user_loader
def load_user(user_id: str):
    """Flask-Login callback to load a user from the DB."""
    try:
        return db.session.get(User, int(user_id))
    except Exception:
        return None


csrf = CSRFProtect()

# -------------------------------------------------------------------
# Multi-tenancy helpers
# -------------------------------------------------------------------


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _sanitize_tenant_id(v: str) -> str:
    v = (v or "").strip().lower()
    v = re.sub(r"[^a-z0-9\-]+", "-", v)
    v = re.sub(r"-{2,}", "-", v).strip("-")
    return v


def _load_tenants(tenants_file: Path) -> List[Dict[str, Any]]:
    """
    Expected tenants.json format:
      [
        {"id":"demo","name":"Demo Tenant","is_demo":true},
        {"id":"rccg-por","name":"RCCG POR (Live)","is_demo":false}
      ]
    """
    data = _load_json(tenants_file, [])
    if not isinstance(data, list):
        return []

    out: List[Dict[str, Any]] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        tid = _sanitize_tenant_id(str(row.get("id") or ""))
        if not tid:
            continue
        out.append(
            {
                "id": tid,
                "name": str(row.get("name") or tid),
                "is_demo": bool(row.get("is_demo", False)),
            }
        )
    return out


def _tenants_by_id(tenants: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    idx: Dict[str, Dict[str, Any]] = {}
    for tnt in tenants:
        tid = _sanitize_tenant_id(str(tnt.get("id") or ""))
        if tid:
            idx[tid] = tnt
    return idx


def _resolve_tenant_id_from_request(default_tenant: str, valid_ids: set[str]) -> str:
    """
    Resolution order (simple + debuggable):
      0) CHURCHOPS_TENANT_ID env var (locks tenant for this deployment)
      1) X-ChurchOps-Tenant header
      2) ?tenant=<id> query param
      3) fallback to default_tenant
    """
    locked = _sanitize_tenant_id(os.environ.get("CHURCHOPS_TENANT_ID", ""))
    if locked:
        if locked in valid_ids:
            return locked
        raise RuntimeError(
            f"Unknown CHURCHOPS_TENANT_ID='{locked}'. Valid tenants: {', '.join(sorted(valid_ids))}"
        )

    if not has_request_context():
        tid = _sanitize_tenant_id(default_tenant)
        return tid if (tid and tid in valid_ids) else (next(iter(valid_ids)) if valid_ids else "demo")

    h = request.headers.get("X-ChurchOps-Tenant", "")
    tid = _sanitize_tenant_id(h)
    if tid and tid in valid_ids:
        return tid

    q = request.args.get("tenant", "")
    tid = _sanitize_tenant_id(q)
    if tid and tid in valid_ids:
        return tid

    tid = _sanitize_tenant_id(default_tenant)
    if tid and tid in valid_ids:
        return tid

    return next(iter(valid_ids), "demo") if valid_ids else "demo"


def _user_db_tenant_slug() -> str | None:
    """
    If the logged-in user is tenant-scoped (not super_admin),
    return their DB tenant slug (Tenant.slug). Otherwise None.
    """
    try:
        if not current_user.is_authenticated:
            return None

        role = (getattr(current_user, "role", "") or "").strip().lower()
        if role == "super_admin" or bool(getattr(current_user, "is_super_admin", False)):
            return None

        tenant = getattr(current_user, "tenant", None)
        if tenant and getattr(tenant, "slug", None):
            return _sanitize_tenant_id(str(tenant.slug))

        tenant_id = getattr(current_user, "tenant_id", None)
        if tenant_id:
            tnt = db.session.get(Tenant, int(tenant_id))
            if tnt and tnt.slug:
                return _sanitize_tenant_id(str(tnt.slug))

        return None
    except Exception:
        return None


# -------------------------------------------------------------------
# i18n helpers
# -------------------------------------------------------------------


def _norm_lang(v: str, default: str = "en") -> str:
    """
    Normalize lang codes:
      - 'fr-CA' / 'fr_CA' -> 'fr'
      - 'en-US' -> 'en'
      - '' -> default
      - unknown -> default
    """
    raw = (v or "").strip().lower()
    if not raw:
        return default
    raw = raw.replace("_", "-")
    base = raw.split("-")[0].strip()
    return base if base in I18N_SUPPORTED else default


def _norm_lang_or_blank(v: str) -> str:
    """
    Like _norm_lang but returns '' when v is empty/unknown.
    Useful when detecting whether a user *explicitly* chose a language.
    """
    raw = (v or "").strip().lower()
    if not raw:
        return ""
    raw = raw.replace("_", "-")
    base = raw.split("-")[0].strip()
    return base if base in I18N_SUPPORTED else ""


def _parse_accept_language(header: str) -> str:
    """
    Very small parser: picks the first supported language seen in the header.
    Examples:
      'fr' -> fr
      'fr-CA,fr;q=0.9,en;q=0.8' -> fr
      'en-US,en;q=0.9' -> en
    """
    h = (header or "").strip().lower()
    if not h:
        return "en"

    parts = [p.strip() for p in h.split(",") if p.strip()]
    for p in parts:
        lang = p.split(";")[0].strip()
        if not lang:
            continue
        base = lang.split("-")[0]
        if base in I18N_SUPPORTED:
            return base

    return "en"


def _get_effective_lang() -> str:
    """
    Priority:
      1) ?lang=fr (or ?language=fr)
      2) session['lang'] (if set)
      3) Accept-Language header
      4) fallback 'en'
    """
    try:
        q_raw = request.args.get("lang", "") or request.args.get("language", "")
        q = _norm_lang_or_blank(q_raw)
        if q:
            return q
    except Exception:
        pass

    try:
        s = _norm_lang_or_blank(session.get("lang", ""))
        if s:
            return s
    except Exception:
        pass

    try:
        return _parse_accept_language(request.headers.get("Accept-Language", ""))
    except Exception:
        return "en"


def _t(key: str, default: str | None = None) -> str:
    # Uses the per-request language (g.lang), falling back safely.
    lang = _norm_lang(getattr(g, "lang", "") or "en", default="en")
    val = _t_core(key, lang)
    if val == key and default is not None:
        return default
    return val


def _lang_url(code: str, next_url: str | None = None) -> str:
    """
    Generates a *relative* /lang/<code>?next=<path> URL.
    This avoids hardcoding host/port and works in dev (5001) + prod (https).
    """
    c = _norm_lang(code, default="en")

    nxt = next_url
    if not nxt:
        try:
            # full_path includes querystring; strip trailing "?" when no query
            nxt = (request.full_path or request.path or "/").strip()
            if nxt.endswith("?"):
                nxt = nxt[:-1]
        except Exception:
            nxt = "/"

    if not str(nxt).startswith("/"):
        nxt = "/"

    try:
        return url_for("set_lang", code=c, next=nxt)
    except Exception:
        return f"/lang/{c}?next={nxt}"


# -------------------------------------------------------------------
# DB bootstrap / schema safety (no alembic yet)
# -------------------------------------------------------------------


def _sqlite_table_exists(table: str) -> bool:
    r = db.session.execute(
        text("SELECT name FROM sqlite_master WHERE type='table' AND name=:t"),
        {"t": table},
    ).first()
    return bool(r)


# -------------------------------------------------------------------
# Permission catalogs (seed data)
# -------------------------------------------------------------------

# Actions are the verbs that appear in Access Control.
DEFAULT_PERMISSION_ACTIONS: List[Dict[str, Any]] = [
    {"key": "view", "label": "View", "sort_order": 10},
    {"key": "edit", "label": "Edit", "sort_order": 20},
    # Future-ready (safe to seed now; enforcement/UI can adopt later)
    {"key": "create", "label": "Create", "sort_order": 30},
    {"key": "delete", "label": "Delete", "sort_order": 40},
    {"key": "approve", "label": "Approve", "sort_order": 50},
    {"key": "assign", "label": "Assign", "sort_order": 60},
    {"key": "export", "label": "Export", "sort_order": 70},
    {"key": "manage", "label": "Manage", "sort_order": 80},
]

# Modules are the feature keys used across the app (routes/permissions/nav).
# This registry is intentionally broader than any single page so the UI can be DB-driven.
DEFAULT_PERMISSION_MODULES: List[Dict[str, Any]] = [
    {"key": "overview", "label": "Overview", "group_name": "Core", "sort_order": 10},
    {"key": "attendance", "label": "Attendance", "group_name": "People", "sort_order": 20},
    {"key": "collections", "label": "Collections", "group_name": "Finance", "sort_order": 30},
    {"key": "expenses", "label": "Expenses", "group_name": "Finance", "sort_order": 40},
    {"key": "followups", "label": "Follow-ups", "group_name": "People", "sort_order": 50},
    {"key": "directory", "label": "Directory", "group_name": "People", "sort_order": 60},
    {"key": "anniversaries", "label": "Anniversaries", "group_name": "People", "sort_order": 70},
    {"key": "volunteers", "label": "Volunteers", "group_name": "Operations", "sort_order": 80},
    {"key": "transport", "label": "Transport", "group_name": "Operations", "sort_order": 90},
    {"key": "resources", "label": "Resources", "group_name": "Operations", "sort_order": 100},
    {"key": "fellowships", "label": "House Fellowships", "group_name": "People", "sort_order": 110},
    {"key": "hf_attendance", "label": "HF Attendance", "group_name": "People", "sort_order": 120},
    {"key": "programs", "label": "Programs", "group_name": "Programs", "sort_order": 130},
    {"key": "action_items", "label": "Action Items", "group_name": "Programs", "sort_order": 140},
    {"key": "tasks", "label": "Tasks", "group_name": "Programs", "sort_order": 150},
    {"key": "documentation", "label": "Documentation", "group_name": "Programs", "sort_order": 160},
    {"key": "backup", "label": "Backup", "group_name": "Admin", "sort_order": 170},
    {"key": "access_control", "label": "Access Control", "group_name": "Admin", "sort_order": 180},
    {"key": "admin", "label": "Admin", "group_name": "Admin", "sort_order": 190},
    {"key": "marketing", "label": "Marketing", "group_name": "Admin", "sort_order": 200},
]


def _seed_permission_catalogs() -> None:
    """Seed permission module/action catalogs (idempotent).

    Step 1 of the redesign: add DB-driven registries without changing enforcement/UI yet.
    """
    now = datetime.utcnow().isoformat(sep=" ", timespec="seconds")

    if _sqlite_table_exists("permission_actions"):
        for a in DEFAULT_PERMISSION_ACTIONS:
            db.session.execute(
                text(
                    """
                    INSERT OR IGNORE INTO permission_actions (key, label, sort_order, created_at, updated_at)
                    VALUES (:key, :label, :sort_order, :created_at, :updated_at)
                    """
                ),
                {
                    "key": a["key"],
                    "label": a["label"],
                    "sort_order": int(a.get("sort_order", 100)),
                    "created_at": now,
                    "updated_at": now,
                },
            )

    if _sqlite_table_exists("permission_modules"):
        for m in DEFAULT_PERMISSION_MODULES:
            db.session.execute(
                text(
                    """
                    INSERT OR IGNORE INTO permission_modules
                        (key, label, group_name, sort_order, is_enabled, created_at, updated_at)
                    VALUES
                        (:key, :label, :group_name, :sort_order, 1, :created_at, :updated_at)
                    """
                ),
                {
                    "key": m["key"],
                    "label": m["label"],
                    "group_name": m.get("group_name", "General"),
                    "sort_order": int(m.get("sort_order", 100)),
                    "created_at": now,
                    "updated_at": now,
                },
            )

    db.session.commit()


def _sqlite_columns(table: str) -> set[str]:
    cols = set()
    for row in db.session.execute(text(f"PRAGMA table_info({table})")).fetchall():
        cols.add(str(row[1]))
    return cols


def _ensure_permission_catalog_schema() -> None:
    """Ensure permission catalog tables have required columns.

    SQLite + SQLAlchemy create_all() will not add new columns to existing tables.
    This migration keeps startup idempotent and prevents OperationalError during seeding.
    """

    # permission_modules
    if _sqlite_table_exists("permission_modules"):
        cols = _sqlite_columns("permission_modules")

        if "group_name" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_modules "
                    "ADD COLUMN group_name VARCHAR(120) NOT NULL DEFAULT 'General'"
                )
            )

        if "sort_order" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_modules "
                    "ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 100"
                )
            )

        if "is_enabled" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_modules "
                    "ADD COLUMN is_enabled BOOLEAN NOT NULL DEFAULT 1"
                )
            )

        if "created_at" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_modules "
                    "ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP"
                )
            )

        if "updated_at" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_modules "
                    "ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP"
                )
            )

        # If an older column name exists (e.g., 'group'), migrate its values into group_name
        if "group" in cols:
            try:
                db.session.execute(
                    text(
                        "UPDATE permission_modules "
                        "SET group_name = group "
                        "WHERE (group_name = 'General' OR group_name IS NULL OR group_name = '') "
                        "AND group IS NOT NULL AND group <> ''"
                    )
                )
            except Exception:
                pass

        # Older deployments used 'group' instead of 'group_name'
        if "group" in cols and "group_name" in _sqlite_columns("permission_modules"):
            # prefer group_name, leave group column in place for backward compatibility
            pass

    # permission_actions
    if _sqlite_table_exists("permission_actions"):
        cols = _sqlite_columns("permission_actions")

        if "label" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_actions "
                    "ADD COLUMN label VARCHAR(120)"
                )
            )

        if "sort_order" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_actions "
                    "ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 100"
                )
            )

        if "created_at" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_actions "
                    "ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP"
                )
            )

        if "updated_at" not in cols:
            db.session.execute(
                text(
                    "ALTER TABLE permission_actions "
                    "ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP"
                )
            )

    db.session.commit()


def _ensure_schema_and_seed(tenants_idx: Dict[str, Dict[str, Any]]) -> None:
    db.create_all()

    if _sqlite_table_exists("users"):
        user_cols = _sqlite_columns("users")
        if "tenant_id" not in user_cols:
            db.session.execute(text("ALTER TABLE users ADD COLUMN tenant_id INTEGER"))
            db.session.execute(text("CREATE INDEX IF NOT EXISTS ix_users_tenant_id ON users (tenant_id)"))
            db.session.commit()

    if not _sqlite_table_exists("tenants"):
        db.session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS tenants (
                    id INTEGER PRIMARY KEY,
                    slug VARCHAR(80) NOT NULL UNIQUE,
                    name VARCHAR(160) NOT NULL,
                    is_demo BOOLEAN NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        db.session.execute(text("CREATE INDEX IF NOT EXISTS ix_tenants_slug ON tenants (slug)"))
        db.session.commit()

    def upsert_tenant(slug: str, name: str, is_demo: bool) -> Tenant:
        tnt = Tenant.query.filter_by(slug=slug).first()
        if tnt:
            tnt.name = name
            tnt.is_demo = bool(is_demo)
            return tnt
        tnt = Tenant(slug=slug, name=name, is_demo=bool(is_demo))
        db.session.add(tnt)
        return tnt

    upsert_tenant("demo", "Demo Tenant", True)

    for slug, row in tenants_idx.items():
        upsert_tenant(slug, str(row.get("name") or slug), bool(row.get("is_demo", False)))

    db.session.commit()

    demo = Tenant.query.filter_by(slug="demo").first()
    if demo and _sqlite_table_exists("users"):
        db.session.execute(
            text(
                """
                UPDATE users
                SET tenant_id = :demo_id
                WHERE tenant_id IS NULL
                  AND LOWER(COALESCE(role, '')) != 'super_admin'
                """
            ),
            {"demo_id": demo.id},
        )
        db.session.commit()

    # Ensure catalog tables have required columns (SQLite does not auto-migrate)
    _ensure_permission_catalog_schema()

    # Seed DB-driven permission catalogs (modules/actions)
    _seed_permission_catalogs()


# -------------------------------------------------------------------
# App factory
# -------------------------------------------------------------------


def create_app() -> Flask:
    app = Flask(__name__, instance_relative_config=True)

    # ---------------------------------------------------------------
    # Language: resolve per request (supports Accept-Language)
    # ---------------------------------------------------------------
    @app.before_request
    def _set_lang_context():
        lang = _norm_lang(_get_effective_lang(), default="en")
        g.lang = lang

        # If explicit query param is used, persist it.
        try:
            q_raw = request.args.get("lang", "") or request.args.get("language", "")
            q_lang = _norm_lang_or_blank(q_raw)
            if q_lang:
                session["lang"] = q_lang
                g.lang = q_lang
        except Exception:
            pass

        # If session isn't set yet, persist the resolved language.
        # (Keeps UI consistent after first hit in a browser)
        try:
            if not session.get("lang"):
                session["lang"] = g.lang
        except Exception:
            pass

    @app.after_request
    def _add_lang_header(resp):
        try:
            resp.headers["Content-Language"] = str(getattr(g, "lang", "en"))
        except Exception:
            pass
        return resp

    @app.context_processor
    def _inject_layout_helpers():
        return {
            "build_nav": build_nav,
            "tenant_id": getattr(g, "tenant_id", None),
            "tenant_slug": getattr(g, "tenant_slug", None),
            "active_tenant": getattr(g, "active_tenant", None),
            "tenant_db_id": getattr(g, "tenant_db_id", None),
            "tenant": getattr(g, "tenant", None),
            "is_demo": getattr(g, "is_demo", None),
            "lang": _norm_lang(getattr(g, "lang", "") or session.get("lang", ""), default="en"),
            "t": _t,
            "lang_url": _lang_url,
            "i18n_supported": tuple(I18N_SUPPORTED),
        }

    # Optional: make '_' available in templates as an alias for t()
    try:
        app.jinja_env.globals["_"] = _t
    except Exception:
        pass

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    app.config["SECRET_KEY"] = os.environ.get(
        "CHURCHOPS_SECRET_KEY",
        "dev-secret-key-change-me",
    )

    # ---------------------------------------------------------------
    # Language route
    # ---------------------------------------------------------------
    @app.get("/lang/<code>")
    def set_lang(code: str):
        session["lang"] = _norm_lang(code, default="en")
        nxt = (request.args.get("next") or "/").strip()
        if not nxt.startswith("/"):
            nxt = "/"
        return redirect(nxt)

    # ---------------------------------------------------------------
    # TENANT REGISTRY (from file) + request context
    # ---------------------------------------------------------------
    BASE_DIR = Path(__file__).resolve().parent
    app.config.setdefault("CHURCHOPS_TENANTS_FILE", str(BASE_DIR / "tenants.json"))
    app.config.setdefault("CHURCHOPS_DEFAULT_TENANT", os.environ.get("CHURCHOPS_DEFAULT_TENANT", "demo"))

    tenants_file = Path(app.config["CHURCHOPS_TENANTS_FILE"])
    tenants_list = _load_tenants(tenants_file)

    tenants_idx: Dict[str, Dict[str, Any]] = _tenants_by_id(tenants_list)
    valid_ids: set[str] = set(tenants_idx.keys()) if tenants_idx else set()
    if "demo" not in valid_ids:
        valid_ids.add("demo")

    def _refresh_tenant_registry_from_db() -> None:
        try:
            rows = Tenant.query.order_by(Tenant.slug.asc()).all()
        except Exception:
            return

        new_idx: Dict[str, Dict[str, Any]] = {}
        for tnt in rows:
            try:
                slug = _sanitize_tenant_id(str(getattr(tnt, "slug", "") or ""))
                if not slug:
                    continue
                new_idx[slug] = {
                    "id": slug,
                    "name": str(getattr(tnt, "name", "") or slug),
                    "is_demo": bool(getattr(tnt, "is_demo", False)),
                    "db_id": int(getattr(tnt, "id", 0) or 0),
                }
            except Exception:
                continue

        if "demo" not in new_idx:
            new_idx["demo"] = {"id": "demo", "name": "Demo Tenant", "is_demo": True, "db_id": None}

        tenants_idx.clear()
        tenants_idx.update(new_idx)

        valid_ids.clear()
        valid_ids.update(set(tenants_idx.keys()))
        if "demo" not in valid_ids:
            valid_ids.add("demo")

    def _session_tenant_slug_from_ids() -> str:
        raw = session.get("tenant_id")
        if raw is None:
            raw = session.get("active_tenant_id")
        if raw is None:
            return ""
        try:
            tid_int = int(raw)
        except Exception:
            return ""
        try:
            tnt = db.session.get(Tenant, tid_int)
            if tnt and getattr(tnt, "slug", None):
                return _sanitize_tenant_id(str(tnt.slug))
        except Exception:
            return ""
        return ""

    # ---------------------------------------------------------------
    # Super-admin: session-based tenant switching (Option 1)
    # ---------------------------------------------------------------
    @app.get("/tenant/use/<tenant_id>")
    def tenant_use(tenant_id: str):
        if not current_user.is_authenticated:
            abort(403)

        role = (getattr(current_user, "role", "") or "").strip().lower()
        if role != "super_admin" and not bool(getattr(current_user, "is_super_admin", False)):
            abort(403)

        tid = _sanitize_tenant_id(tenant_id)
        if not tid or tid not in valid_ids:
            abort(404)

        session["tenant"] = tid
        session["tenant_slug"] = tid

        try:
            trow = tenants_idx.get(tid) or {}
            db_id = trow.get("db_id")
            if db_id is not None and str(db_id).isdigit():
                session["tenant_id"] = int(db_id)
                session["active_tenant_id"] = int(db_id)
        except Exception:
            pass

        nxt = (request.args.get("next") or "/app").strip()
        if not nxt.startswith("/"):
            nxt = "/app"
        return redirect(nxt)

    @app.get("/tenant/clear")
    def tenant_clear():
        if not current_user.is_authenticated:
            abort(403)

        role = (getattr(current_user, "role", "") or "").strip().lower()
        if role != "super_admin" and not bool(getattr(current_user, "is_super_admin", False)):
            abort(403)

        session.pop("tenant", None)
        session.pop("tenant_slug", None)
        session.pop("tenant_id", None)
        session.pop("active_tenant_id", None)

        nxt = (request.args.get("next") or "/app").strip()
        if not nxt.startswith("/"):
            nxt = "/app"
        return redirect(nxt)

    # ---------------------------------------------------------------
    # Tenant context (request-scoped)
    # ---------------------------------------------------------------
    @app.before_request
    def _set_tenant_context():
        path = (request.path or "").strip()

        # Global routes must NEVER resolve a tenant (prevents "demo" hijack / lockout)
        # These routes are used for super-admin and platform-level access.
        if path.startswith(
            (
                "/login",
                "/logout",
                "/admin",
                "/super-admin",
                "/static",
                "/healthz",
                "/lang/",
                "/tenant/",
            )
        ):
            g.tenant_slug = None
            g.tenant_id = None
            g.active_tenant = None
            g.tenant = None
            g.is_demo = False
            g.tenant_db_id = None
            # Avoid sticky session tenant forcing global pages
            session.pop("tenant_slug", None)
            session.pop("tenant", None)
            return

        # Explicit tenant routing: /t/<slug>/...
        tenant_from_path = ""
        try:
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 2 and parts[0] == "t":
                tenant_from_path = _sanitize_tenant_id(parts[1])
        except Exception:
            tenant_from_path = ""

        if tenant_from_path and tenant_from_path in valid_ids:
            tenant_slug = tenant_from_path
        elif tenant_from_path and tenant_from_path not in valid_ids:
            # Explicit tenant path, but unknown slug -> 404
            abort(404)
        else:
            user_tenant = _user_db_tenant_slug()
            if user_tenant and user_tenant in valid_ids:
                tenant_slug = user_tenant
            else:
                chosen = ""
                try:
                    role = (getattr(current_user, "role", "") or "").strip().lower()
                    is_sa = role == "super_admin" or bool(getattr(current_user, "is_super_admin", False))
                    if is_sa:
                        chosen = _sanitize_tenant_id(session.get("tenant", "") or "")
                        if not chosen:
                            chosen = _sanitize_tenant_id(session.get("tenant_slug", "") or "")
                        if not chosen:
                            chosen = _session_tenant_slug_from_ids()
                except Exception:
                    chosen = ""

                if chosen and chosen in valid_ids:
                    tenant_slug = chosen
                else:
                    tenant_slug = _resolve_tenant_id_from_request(app.config["CHURCHOPS_DEFAULT_TENANT"], valid_ids)

        tenant_row = tenants_idx.get(
            tenant_slug,
            {"id": tenant_slug, "name": tenant_slug, "is_demo": (tenant_slug == "demo"), "db_id": None},
        )

        g.tenant_id = tenant_slug
        g.tenant_slug = tenant_slug
        g.active_tenant = tenant_slug  # used by access_control/permissions.py

        g.tenant = tenant_row
        g.is_demo = bool(tenant_row.get("is_demo", False))
        g.tenant_db_id = tenant_row.get("db_id", None)

        try:
            session["tenant_slug"] = tenant_slug
        except Exception:
            pass

        try:
            role = (getattr(current_user, "role", "") or "").strip().lower()
            is_sa = role == "super_admin" or bool(getattr(current_user, "is_super_admin", False))
            if is_sa:
                session["tenant"] = tenant_slug
                if g.tenant_db_id is not None and str(g.tenant_db_id).isdigit():
                    session["tenant_id"] = int(g.tenant_db_id)
                    session["active_tenant_id"] = int(g.tenant_db_id)
        except Exception:
            pass

    @app.after_request
    def _add_tenant_debug_header(resp):
        try:
            slug = getattr(g, "tenant_slug", None) or ""
            resp.headers["X-ChurchOps-Resolved-Tenant"] = slug
        except Exception:
            pass
        return resp

    # ---------- DATABASE CONFIG ----------
    os.makedirs(app.instance_path, exist_ok=True)

    locked_tenant = _sanitize_tenant_id(os.environ.get("CHURCHOPS_TENANT_ID", ""))
    if locked_tenant:
        tenant_dir = os.path.join(app.instance_path, "tenants", locked_tenant)
        os.makedirs(tenant_dir, exist_ok=True)
        db_path = os.path.join(tenant_dir, "churchops.db")
    else:
        db_path = os.path.join(app.instance_path, "churchops.db")

    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # ---------------------------------------------------------------
    # CSRF SETTINGS
    # ---------------------------------------------------------------
    if os.environ.get("CHURCHOPS_ENV", "").lower() not in ("prod", "production"):
        app.config.setdefault("WTF_CSRF_TIME_LIMIT", None)

    # ---------------------------------------------------------------
    # PROD COOKIE SETTINGS
    # ---------------------------------------------------------------
    if os.environ.get("CHURCHOPS_ENV", "").lower() in ("prod", "production"):
        app.config["SESSION_COOKIE_SECURE"] = True
        app.config["REMEMBER_COOKIE_SECURE"] = True
        app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
        app.config["PREFERRED_URL_SCHEME"] = "https"

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    with app.app_context():
        # Ensure optional Resources models are registered before create_all().
        # Avoid hard failure if the module isn't present yet.
        try:
            import importlib
            importlib.import_module(".models_resources", package=__name__)
        except ModuleNotFoundError as e:
            # Only ignore the case where the module itself is missing.
            if e.name in {f"{__name__}.models_resources", "models_resources"}:
                pass
            else:
                raise
        _ensure_schema_and_seed(tenants_idx)
        _refresh_tenant_registry_from_db()

    # ---------- BLUEPRINTS ----------
    from .routes.auth import auth_bp
    from .routes.collections_routes import collections_bp
    from .routes.expenses import expenses_bp
    from .routes.attendance import attendance_bp
    from .routes.volunteers import volunteers_bp
    from .routes.transport import transport_bp
    from .routes.resources import resources_bp
    from .routes.followups import followups_bp
    from .routes.access_settings import access_bp
    from .routes.home import home_bp
    from .routes.overview import overview_bp
    from .routes.hf_attendance import hf_attendance_bp
    from .routes.backup import backup_bp
    from .routes.directory import directory_bp
    from .routes import directory_import
    from .routes import directory_months
    from .routes.tasks import tasks_bp
    from .routes.anniversaries import anniversaries_bp
    from .routes.programs import programs_bp
    from .routes.action_items import action_items_bp
    from .routes.marketing import marketing_bp
    from .routes.admin import admin_bp
    from .routes.documentation import documentation_bp

    app.register_blueprint(home_bp, url_prefix="/app")
    app.register_blueprint(auth_bp)
    app.register_blueprint(collections_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(volunteers_bp)
    app.register_blueprint(transport_bp)
    app.register_blueprint(resources_bp)
    app.register_blueprint(followups_bp)
    app.register_blueprint(access_bp)
    app.register_blueprint(overview_bp)
    app.register_blueprint(hf_attendance_bp)
    app.register_blueprint(backup_bp)
    app.register_blueprint(directory_bp)
    app.register_blueprint(documentation_bp)
    app.register_blueprint(tasks_bp, url_prefix="/tasks")
    app.register_blueprint(anniversaries_bp)
    app.register_blueprint(programs_bp)
    app.register_blueprint(action_items_bp, url_prefix="/action-items")
    app.register_blueprint(marketing_bp)
    app.register_blueprint(admin_bp)

    # -------------------------------------------------------------------
    # DEMO / READ-ONLY GUARD
    # -------------------------------------------------------------------
    DEMO_READONLY = os.environ.get("CHURCHOPS_DEMO_READONLY", "1") == "1"
    WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    AUTH_ENDPOINT_ALLOWLIST = {
        "auth.login",
        "auth.logout",
        "auth.forgot_password",
        "auth.reset_password",
        "auth.register",
        "auth_bp.login",
        "auth_bp.logout",
        "login",
        "logout",
    }

    BLOCKED_PREFIXES_FOR_DEMO = ("/access", "/backup")

    @app.before_request
    def _viewer_read_only_guard():
        if not DEMO_READONLY:
            return

        try:
            if not bool(getattr(g, "is_demo", False)):
                return
        except Exception:
            return

        if not current_user.is_authenticated:
            return

        role = (getattr(current_user, "role", "") or "").lower()

        if role == "super_admin":
            return

        if role in ("viewer", "minister"):
            if request.method in WRITE_METHODS:
                if request.endpoint not in AUTH_ENDPOINT_ALLOWLIST:
                    abort(403)

            if request.path.startswith(BLOCKED_PREFIXES_FOR_DEMO):
                abort(403)

    return app
