# backend/churchops/routes/auth.py

from __future__ import annotations

import os
from datetime import datetime

from flask import Blueprint, request, redirect, url_for, g, current_app
from markupsafe import Markup
from flask_login import (
    login_user,
    logout_user,
    current_user,
)
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from ..models import User, Tenant, db, Role
from flask_wtf.csrf import generate_csrf

from churchops.services.emailer import send_password_reset_email


# ---------------------------------------------------------------------
# Blueprint – MUST be defined before any @auth_bp.route decorators
# ---------------------------------------------------------------------

def _tenant_slug_from_next(nxt: str) -> str:
    try:
        p = (nxt or "").strip()
        if not p.startswith("/"):
            return ""
        m = re.match(r"^/t/([a-z0-9\-]+)(?:/|$)", p.lower())
        return (m.group(1) if m else "")
    except Exception:
        return ""


def _ensure_role_row(tenant_id: int, key: str) -> Optional[int]:
    """Ensure Role row exists for tenant and return its id (or None)."""
    if not tenant_id or not key:
        return None
    k = (key or "").strip().lower()
    if not k:
        return None
    try:
        row = Role.query.filter_by(tenant_id=int(tenant_id), key=k).first()
        if row:
            return int(row.id)
    except Exception:
        return None

    try:
        row = Role(tenant_id=int(tenant_id), key=k, name=k.replace("_", " ").title(), is_system=True)
        db.session.add(row)
        db.session.commit()
        return int(row.id)
    except Exception:
        try:
            db.session.rollback()
        except Exception:
            pass
        return None

auth_bp = Blueprint("auth", __name__)


def _is_prod() -> bool:
    env = (os.environ.get("CHURCHOPS_ENV", "") or "").strip().lower()
    return env in ("prod", "production")


# ---------------------------------------------------------------------
# Tenant helpers for auth (keeps your UI/flow unchanged)
# ---------------------------------------------------------------------
def _current_tenant_slug() -> str:
    """Resolve tenant slug for auth pages without persisting a tenant lock.

    Priority:
      1) g.tenant_slug (when the request is already in a tenant route)
      2) form field tenant_slug (hidden input)
      3) query param ?tenant=
      4) next param (query or form): /t/<slug>/...
    """
    try:
        slug = getattr(g, "tenant_slug", None)
        if slug:
            return str(slug).strip().lower()
    except Exception:
        pass

    try:
        f = (request.form.get("tenant_slug", "") or "").strip().lower()
        if f:
            return f
    except Exception:
        pass

    try:
        q = (request.args.get("tenant", "") or "").strip().lower()
        if q:
            return q
    except Exception:
        pass

    try:
        nxt = (request.args.get("next", "") or request.form.get("next", "") or "").strip()
        return _tenant_slug_from_next(nxt) or ""
    except Exception:
        return ""


def _with_tenant(path: str) -> str:
    slug = (_current_tenant_slug() or "").strip().lower()
    if not slug:
        return path
    sep = "&" if "?" in path else "?"
    return f"{path}{sep}tenant={slug}"


def _tenant_badge_html() -> str:
    slug = _current_tenant_slug()
    if not slug:
        return ""
    return f"""
      <p class="auth-hint">
        Tenant: <b>{Markup.escape(slug)}</b>
      </p>
    """


def _current_tenant_row() -> Tenant | None:
    slug = _current_tenant_slug()
    return Tenant.query.filter_by(slug=slug).first()


# ---------------------------------------------------------------------
# Small helper to wrap auth pages (login/register) in a simple shell
# ---------------------------------------------------------------------
def _render_auth_page(inner_html: str, title: str) -> str:
    """
    Tiny helper: wrap auth forms in a full HTML page using style.css.
    No nav bar here – just the centered card.
    """
    return f"""<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8" />
    <title>{Markup.escape(title)}</title>
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <link rel="stylesheet" href="/static/style.css?v=4" />
    <style>
      body {{
        margin: 0;
        min-height: 100vh;
        background:
          radial-gradient(900px 450px at 20% 10%, rgba(91,33,255,.18), transparent 60%),
          radial-gradient(900px 450px at 80% 20%, rgba(34,197,94,.10), transparent 60%),
          radial-gradient(900px 450px at 50% 95%, rgba(59,130,246,.10), transparent 60%),
          linear-gradient(180deg, rgba(244,245,251,1), rgba(244,245,251,.8));
      }}
      body.dark-mode {{
        background:
          radial-gradient(900px 450px at 20% 10%, rgba(91,33,255,.20), transparent 60%),
          radial-gradient(900px 450px at 80% 20%, rgba(34,197,94,.12), transparent 60%),
          radial-gradient(900px 450px at 50% 95%, rgba(59,130,246,.12), transparent 60%),
          linear-gradient(180deg, rgba(2,6,23,1), rgba(2,6,23,.92));
      }}

      .auth-shell {{
        min-height: 100vh;
        display: grid;
        place-items: center;
        padding: 22px 16px;
      }}

      .auth-card {{
        width: 100%;
        max-width: 520px;
        border-radius: 18px;
        padding: 18px 18px 16px;
        border: 1px solid rgba(148,163,184,.35);
        background: rgba(255,255,255,.70);
        backdrop-filter: blur(10px);
        box-shadow: 0 18px 60px rgba(15,23,42,.12);
      }}
      body.dark-mode .auth-card {{
        background: rgba(2,6,23,.66);
        border-color: rgba(51,65,85,.75);
        box-shadow: 0 18px 60px rgba(0,0,0,.35);
      }}

      .auth-brand {{
        display:flex;
        align-items:center;
        justify-content:space-between;
        gap: 10px;
        margin-bottom: 12px;
      }}
      .auth-brand .brand-left {{
        display:flex;
        flex-direction:column;
        gap: 2px;
      }}
      .auth-brand .brand-name {{
        font-weight: 950;
        font-size: 1.05rem;
        letter-spacing: .2px;
      }}
      .auth-brand .brand-tag {{
        font-size: .84rem;
        color: var(--color-text-muted, #6b7280);
      }}
      body.dark-mode .auth-brand .brand-tag {{
        color: #9ca3af;
      }}

      .auth-card h1 {{
        margin: 0 0 6px 0;
        font-size: 1.35rem;
        letter-spacing: .1px;
      }}
      .auth-subtitle {{
        margin: 0 0 12px 0;
        color: var(--color-text-muted, #6b7280);
        font-size: .92rem;
        line-height: 1.35;
      }}
      body.dark-mode .auth-subtitle {{
        color: #9ca3af;
      }}

      .auth-error {{
        margin: 10px 0 12px;
        padding: 10px 12px;
        border-radius: 12px;
        border: 1px solid rgba(239,68,68,.35);
        background: rgba(239,68,68,.08);
        color: #b91c1c;
        font-weight: 700;
      }}
      body.dark-mode .auth-error {{
        color: #fecaca;
        border-color: rgba(239,68,68,.45);
        background: rgba(239,68,68,.12);
      }}

      .auth-success {{
        margin: 10px 0 12px;
        padding: 10px 12px;
        border-radius: 12px;
        border: 1px solid rgba(34,197,94,.35);
        background: rgba(34,197,94,.10);
        color: #166534;
        font-weight: 800;
      }}
      body.dark-mode .auth-success {{
        color: #bbf7d0;
        border-color: rgba(34,197,94,.45);
        background: rgba(34,197,94,.14);
      }}

      .form-row label {{
        font-weight: 800;
        font-size: .86rem;
      }}

      .form-row input,
      .form-row select {{
        width: 100%;
        border-radius: 12px;
        padding: 11px 12px;
        border: 1px solid rgba(148,163,184,.55);
        background: rgba(255,255,255,.92);
      }}
      body.dark-mode .form-row input,
      body.dark-mode .form-row select {{
        background: rgba(2,6,23,.88);
        border-color: rgba(51,65,85,.95);
        color: #e5e7eb;
      }}

      .form-row input:focus,
      .form-row select:focus {{
        outline: none;
        border-color: rgba(91,33,255,.55);
        box-shadow: 0 0 0 3px rgba(91,33,255,.18);
      }}

      .password-wrap {{
        position: relative;
      }}
      .pw-toggle {{
        position: absolute;
        right: 10px;
        top: 50%;
        transform: translateY(-50%);
        border: 1px solid rgba(148,163,184,.45);
        background: rgba(255,255,255,.7);
        padding: 6px 10px;
        border-radius: 999px;
        cursor: pointer;
        font-weight: 900;
        font-size: .78rem;
        line-height: 1;
      }}
      body.dark-mode .pw-toggle {{
        background: rgba(2,6,23,.55);
        border-color: rgba(51,65,85,.85);
        color: #e5e7eb;
      }}

      .auth-actions {{
        display:flex;
        gap: 10px;
        align-items:center;
        justify-content:space-between;
        margin-top: 12px;
        flex-wrap: wrap;
      }}
      .auth-actions .btn {{
        border-radius: 12px;
      }}
      .auth-actions .btn-primary {{
        flex: 1 1 170px;
      }}

      .auth-switch {{
        margin-top: 14px;
        font-size: .92rem;
        color: var(--color-text-muted, #6b7280);
      }}
      body.dark-mode .auth-switch {{
        color: #9ca3af;
      }}
      .auth-switch a {{
        font-weight: 900;
      }}

      .auth-hint {{
        margin-top: 10px;
        font-size: .86rem;
        color: var(--color-text-muted, #6b7280);
        line-height: 1.35;
      }}
      body.dark-mode .auth-hint {{
        color: #9ca3af;
      }}

      @media (max-width: 420px) {{
        .auth-card {{ padding: 16px; }}
        .pw-toggle {{ padding: 6px 9px; }}
      }}
    </style>
</head>
<body>
  <div class="auth-shell">
    {inner_html}
  </div>

  <script>
  // Password show/hide
  (function () {{
    function wireToggle(btnId, inputId) {{
      var btn = document.getElementById(btnId);
      var pw = document.getElementById(inputId);
      if (!btn || !pw) return;
      btn.addEventListener('click', function (e) {{
        e.preventDefault();
        var isHidden = (pw.getAttribute('type') === 'password');
        pw.setAttribute('type', isHidden ? 'text' : 'password');
        btn.textContent = isHidden ? 'Hide' : 'Show';
        try {{ pw.focus(); }} catch (err) {{}}
      }});
    }}
    wireToggle('pwToggle', 'password');
    wireToggle('pwToggle2', 'password2');
  }})();
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------
# Role-based landing logic (home.py imports this)
# ---------------------------------------------------------------------
def _default_landing_for(user: User) -> str:
    role = (user.role or "").lower()
    dept = (user.department or "").strip().lower()

    if getattr(user, "is_admin", False) or getattr(user, "is_pastor", False) or role in ("admin", "pastor"):
        return "/dashboard"

    if role in ("hod", "minister"):
        if dept.startswith("finance"):
            return "/collections/summary"
        if dept.startswith("usher"):
            return "/attendance/summary"
        if "house" in dept and "fellow" in dept:
            return "/fellowships/attendance"
        return "/volunteers/summary"

    return "/volunteers/summary"


# ---------------------------------------------------------------------
# Authentication helper
# ---------------------------------------------------------------------
def authenticate(username: str, password: str) -> User | None:
    username = (username or "").strip().lower()
    if not username:
        return None

    su = User.query.filter_by(username=username, tenant_id=None).first()
    if su and (su.role or "").lower() == "super_admin" and check_password_hash(su.password_hash, password):
        return su

    t = _current_tenant_row()

    # If no tenant was provided on /login, allow "unique username/email" auto-resolution:
    # - If the identifier exists in exactly one tenant, authenticate against that tenant.
    # - If it exists in multiple tenants, require the tenant link (/t/<slug>/...) to avoid ambiguity.
    if t is None:
        try:
            from sqlalchemy import or_  # type: ignore
        except Exception:
            or_ = None  # type: ignore

        q = User.query.filter(User.tenant_id.isnot(None))
        if or_ is not None:
            q = q.filter(or_(User.username == username, User.email == username))
        else:
            # minimal fallback if sqlalchemy.or_ isn't available for some reason
            q = q.filter((User.username == username) | (User.email == username))  # type: ignore

        matches = q.all()
        if len(matches) == 1:
            cand = matches[0]
            if check_password_hash(cand.password_hash, password):
                return cand
        return None

    if not t:
        return None

    user = User.query.filter_by(username=username, tenant_id=t.id).first()
    if user and check_password_hash(user.password_hash, password):
        return user

    return None


# ---------------------------------------------------------------------
# Password reset (token)
# ---------------------------------------------------------------------
def _reset_serializer() -> URLSafeTimedSerializer:
    secret = (current_app.config.get("SECRET_KEY") or "").strip() or "dev-secret-key-change-me"
    return URLSafeTimedSerializer(secret_key=secret, salt="churchops.password-reset.v1")


def _make_reset_token(user: User) -> str:
    payload = {
        "uid": int(getattr(user, "id")),
        "tenant_id": getattr(user, "tenant_id", None),
        "role": (getattr(user, "role", "") or "").strip().lower(),
        "ts": int(datetime.utcnow().timestamp()),
    }
    return _reset_serializer().dumps(payload)


def _load_reset_token(token: str, max_age_seconds: int) -> dict | None:
    try:
        data = _reset_serializer().loads(token, max_age=max_age_seconds)
    except SignatureExpired:
        return None
    except BadSignature:
        return None
    except Exception:
        return None

    if not isinstance(data, dict):
        return None
    if "uid" not in data:
        return None
    return data


def _user_email(user: User) -> str:
    try:
        v = getattr(user, "email", None)
        return (v or "").strip().lower()
    except Exception:
        return ""


# ---------------------------------------------------------------------
# Super Admin: Create tenant users (admin/pastor/hod/minister/viewer)
# ---------------------------------------------------------------------
@auth_bp.route("/super-admin/create-user", methods=["GET", "POST"])
def super_admin_create_user():
    if not current_user.is_authenticated:
        return redirect(_with_tenant("/login"))

    if (getattr(current_user, "role", "") or "").lower() != "super_admin":
        return redirect("/")

    error: str | None = None
    success: str | None = None

    tenant_slug = ""
    username = ""
    email = ""
    role = "admin"
    department = ""

    if request.method == "POST":
        tenant_slug = (request.form.get("tenant_slug") or "").strip().lower()
        username = (request.form.get("username") or "").strip().lower()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        role = (request.form.get("role") or "admin").strip().lower()
        department = (request.form.get("department") or "").strip()

        try:
            if not tenant_slug:
                raise ValueError("Tenant is required")

            t = Tenant.query.filter_by(slug=tenant_slug).first()
            if not t:
                raise ValueError("Tenant not found")

            if not username:
                raise ValueError("Username is required")

            if not password:
                raise ValueError("Password is required")

            allowed_roles = {"admin", "pastor", "hod", "minister", "viewer"}
            if role not in allowed_roles:
                raise ValueError("Invalid role")

            dept_value = department if role in ("hod", "minister") else ""

            existing = User.query.filter_by(username=username, tenant_id=t.id).first()
            if existing:
                raise ValueError("Username already exists in this tenant")

            new_user = User(
                tenant_id=t.id,
                username=username,
                password_hash=generate_password_hash(password),
                role=role,
                department=dept_value,
            )
            # multi-role (best effort)
            try:
                rid = _ensure_role_row(int(t.id), role)
                if rid is not None:
                    new_user.role_id = int(rid)
                    try:
                        rr = Role.query.get(int(rid))
                        if rr:
                            new_user.roles = [rr]
                    except Exception:
                        pass
            except Exception:
                pass

            try:
                if email and hasattr(new_user, "email"):
                    setattr(new_user, "email", email)
            except Exception:
                pass

            try:
                db.session.add(new_user)
                db.session.commit()

                success = f"User '{username}' created successfully in tenant '{t.slug}'."
                password = ""

            except Exception:
                db.session.rollback()
                error = "Username already exists in this tenant"

        except ValueError as e:
            error = str(e)

    tenants = Tenant.query.order_by(Tenant.slug.asc()).all()
    csrf = generate_csrf()
    error_block = f'<p class="auth-error">{Markup.escape(error)}</p>' if error else ""
    success_block = f'<p class="auth-success">{Markup.escape(success)}</p>' if success else ""

    tenant_options = "\n".join(
        [
            f'<option value="{Markup.escape(t.slug)}" {"selected" if t.slug == tenant_slug else ""}>{Markup.escape(t.slug)} — {Markup.escape(t.name)}</option>'
            for t in tenants
        ]
    )

    role_options = "\n".join(
        [
            f'<option value="admin" {"selected" if role=="admin" else ""}>Admin</option>',
            f'<option value="pastor" {"selected" if role=="pastor" else ""}>Pastor</option>',
            f'<option value="hod" {"selected" if role=="hod" else ""}>Head of Department</option>',
            f'<option value="minister" {"selected" if role=="minister" else ""}>Minister</option>',
            f'<option value="viewer" {"selected" if role=="viewer" else ""}>Viewer</option>',
        ]
    )

    inner = f"""
    <div class="auth-card">
      <div class="auth-brand">
        <div class="brand-left">
          <div class="brand-name">ChurchOps</div>
          <div class="brand-tag">Super Admin • Create tenant users</div>
        </div>
      </div>

      <h1>Create user</h1>
      <p class="auth-subtitle">
        Create an account inside a specific tenant (admin/pastor/hod/minister/viewer).
      </p>

      {error_block}
      {success_block}

      <form method="post" autocomplete="on">
        <input type="hidden" name="csrf_token" value="{csrf}">
            <input type="hidden" name="next" value="{Markup.escape(nxt)}">
            <input type="hidden" name="tenant_slug" value="{Markup.escape(_current_tenant_slug() or "")}">

        <div class="form-row">
          <label for="tenant_slug">Tenant</label>
          <select id="tenant_slug" name="tenant_slug" required>
            <option value="">Select a tenant...</option>
            {tenant_options}
          </select>
        </div>

        <div class="form-row">
          <label for="username">Username</label>
          <input
            id="username"
            name="username"
            type="text"
            value="{Markup.escape(username)}"
            autocomplete="username"
            required
          />
        </div>

        <div class="form-row">
          <label for="email">Email (for password reset)</label>
          <input
            id="email"
            name="email"
            type="email"
            value="{Markup.escape(email)}"
            placeholder="name@example.com"
            autocomplete="email"
          />
        </div>

        <div class="form-row">
          <label for="password">Password</label>
          <div class="password-wrap">
            <input
              id="password"
              name="password"
              type="password"
              autocomplete="new-password"
              required
            />
            <button class="pw-toggle" id="pwToggle" type="button">Show</button>
          </div>
        </div>

        <div class="form-row">
          <label for="role">Role</label>
          <select id="role" name="role" required>
            {role_options}
          </select>
        </div>

        <div class="form-row">
          <label for="department">Department (required for HOD / Minister)</label>
          <input id="department" name="department" value="{Markup.escape(department)}" placeholder="Choir, Ushering, Children...">
        </div>

        <div class="auth-actions">
          <button type="submit" class="btn btn-primary">Create user</button>
          <a class="btn" href="/">Done</a>
        </div>
      </form>

      <p class="auth-hint">
        Tip: Add an email now so “Forgot password” works later.
      </p>
    </div>
    """
    return _render_auth_page(inner, "Super Admin • Create user")


# ---------------------------------------------------------------------
# Forgot password
# ---------------------------------------------------------------------
@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect("/")

    error: str | None = None
    success: str | None = None
    ident = ""

    if request.method == "POST":
        ident = (request.form.get("ident") or "").strip()
        ident_l = ident.lower().strip()

        success = "If an account exists for that email/username, a reset link has been sent."

        user: User | None = None

        if "@" in ident_l:
            try:
                if hasattr(User, "email"):
                    user = (
                        User.query.filter(User.tenant_id.is_(None))
                        .filter(getattr(User, "email") == ident_l)
                        .first()
                    )
            except Exception:
                user = None

            if user is None:
                try:
                    t = _current_tenant_row()
                    if t and hasattr(User, "email"):
                        user = (
                            User.query.filter(User.tenant_id == t.id)
                            .filter(getattr(User, "email") == ident_l)
                            .first()
                        )
                except Exception:
                    user = None

        if user is None and ident_l:
            try:
                su = User.query.filter_by(username=ident_l, tenant_id=None).first()
                if su and (su.role or "").lower() == "super_admin":
                    user = su
            except Exception:
                user = None

        if user is None and ident_l:
            try:
                t = _current_tenant_row()
                if t:
                    user = User.query.filter_by(username=ident_l, tenant_id=t.id).first()
            except Exception:
                user = None

        try:
            if user is not None:
                to_addr = _user_email(user)
                if to_addr:
                    token = _make_reset_token(user)

                    tenant_slug_for_link = ""
                    try:
                        if getattr(user, "tenant", None) is not None and getattr(user.tenant, "slug", None):
                            tenant_slug_for_link = str(user.tenant.slug).strip().lower()
                    except Exception:
                        tenant_slug_for_link = ""

                    if tenant_slug_for_link:
                        reset_url = url_for(
                            "auth.reset_password",
                            token=token,
                            tenant=tenant_slug_for_link,
                            _external=True,
                        )
                    else:
                        reset_url = url_for("auth.reset_password", token=token, _external=True)

                    send_password_reset_email(
                        to_addr=to_addr,
                        reset_url=reset_url,
                        tenant_slug=tenant_slug_for_link or None,
                        username=getattr(user, "username", None),
                    )
        except RuntimeError:
            show_link = (os.environ.get("CHURCHOPS_SHOW_RESET_LINK", "0") == "1")
            if not _is_prod() and user is not None and show_link:
                token = _make_reset_token(user)

                tenant_slug_for_link = ""
                try:
                    if getattr(user, "tenant", None) is not None and getattr(user.tenant, "slug", None):
                        tenant_slug_for_link = str(user.tenant.slug).strip().lower()
                except Exception:
                    tenant_slug_for_link = ""

                if tenant_slug_for_link:
                    reset_url = url_for(
                        "auth.reset_password",
                        token=token,
                        tenant=tenant_slug_for_link,
                        _external=True,
                    )
                else:
                    reset_url = url_for("auth.reset_password", token=token, _external=True)

                success = f"Email not configured. DEV reset link: {reset_url}"
            else:
                success = "If an account exists for that email/username, a reset link has been sent."
        except Exception:
            success = "If an account exists for that email/username, a reset link has been sent."

    csrf = generate_csrf()
    error_block = f'<p class="auth-error">{Markup.escape(error)}</p>' if error else ""
    success_block = f'<p class="auth-success">{Markup.escape(success)}</p>' if success else ""

    inner = f"""
    <div class="auth-card">
      <div class="auth-brand">
        <div class="brand-left">
          <div class="brand-name">ChurchOps</div>
          <div class="brand-tag">Reset access</div>
        </div>
      </div>

      <h1>Forgot your password?</h1>
      <p class="auth-subtitle">
        Enter your email (preferred) or username. If an account exists, we’ll email a reset link.
      </p>

      {_tenant_badge_html()}

      {error_block}
      {success_block}

      <form method="post" autocomplete="on">
        <input type="hidden" name="csrf_token" value="{csrf}">

        <div class="form-row">
          <label for="ident">Email or Username</label>
          <input
            id="ident"
            name="ident"
            type="text"
            value="{Markup.escape(ident)}"
            placeholder="name@example.com or stephen"
            required
            autofocus
          />
        </div>

        <div class="auth-actions">
          <button class="btn btn-primary" type="submit">Send reset link</button>
          <a class="btn" href="{_with_tenant('/login')}">Back</a>
        </div>
      </form>

      <p class="auth-hint">
        Note: The reset link expires automatically.
      </p>
    </div>
    """
    return _render_auth_page(inner, "Forgot password")


# ---------------------------------------------------------------------
# Reset password
# ---------------------------------------------------------------------
@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    if current_user.is_authenticated:
        return redirect("/")

    try:
        max_age = int(os.environ.get("CHURCHOPS_RESET_TOKEN_TTL_SECONDS", "3600"))
    except Exception:
        max_age = 3600

    data = _load_reset_token(token, max_age_seconds=max_age)
    if not data:
        inner = f"""
        <div class="auth-card">
          <div class="auth-brand">
            <div class="brand-left">
              <div class="brand-name">ChurchOps</div>
              <div class="brand-tag">Reset access</div>
            </div>
          </div>

          <h1>Reset link expired</h1>
          <p class="auth-subtitle">
            This reset link is invalid or has expired. Please request a new one.
          </p>

          <div class="auth-actions">
            <a class="btn btn-primary" href="{_with_tenant('/forgot-password')}">Request a new link</a>
            <a class="btn" href="{_with_tenant('/login')}">Back to sign in</a>
          </div>
        </div>
        """
        return _render_auth_page(inner, "Reset password")

    user: User | None = None
    try:
        uid = int(data.get("uid"))
        user = db.session.get(User, uid)
    except Exception:
        user = None

    if not user:
        inner = f"""
        <div class="auth-card">
          <h1>Reset link invalid</h1>
          <p class="auth-subtitle">Please request a new reset link.</p>
          <div class="auth-actions">
            <a class="btn btn-primary" href="{_with_tenant('/forgot-password')}">Request a new link</a>
            <a class="btn" href="{_with_tenant('/login')}">Back to sign in</a>
          </div>
        </div>
        """
        return _render_auth_page(inner, "Reset password")

    try:
        tok_tenant_id = data.get("tenant_id", None)
        if tok_tenant_id is None:
            if getattr(user, "tenant_id", None) is not None:
                raise ValueError("tenant mismatch")
        else:
            if int(getattr(user, "tenant_id", -1) or -1) != int(tok_tenant_id):
                raise ValueError("tenant mismatch")
    except Exception:
        inner = f"""
        <div class="auth-card">
          <h1>Reset link invalid</h1>
          <p class="auth-subtitle">Please request a new reset link.</p>
          <div class="auth-actions">
            <a class="btn btn-primary" href="{_with_tenant('/forgot-password')}">Request a new link</a>
            <a class="btn" href="{_with_tenant('/login')}">Back to sign in</a>
          </div>
        </div>
        """
        return _render_auth_page(inner, "Reset password")

    error: str | None = None
    success: str | None = None

    if request.method == "POST":
        pw1 = request.form.get("password") or ""
        pw2 = request.form.get("password2") or ""

        try:
            if not pw1 or len(pw1.strip()) < 8:
                raise ValueError("Password must be at least 8 characters.")
            if pw1 != pw2:
                raise ValueError("Passwords do not match.")

            user.password_hash = generate_password_hash(pw1)
            db.session.commit()

            success = "Password updated. You can now sign in."
        except ValueError as e:
            error = str(e)
        except Exception:
            db.session.rollback()
            error = "Could not update password. Try again."

    csrf = generate_csrf()
    error_block = f'<p class="auth-error">{Markup.escape(error)}</p>' if error else ""
    success_block = f'<p class="auth-success">{Markup.escape(success)}</p>' if success else ""

    if success:
        inner = f"""
        <div class="auth-card">
          <div class="auth-brand">
            <div class="brand-left">
              <div class="brand-name">ChurchOps</div>
              <div class="brand-tag">Reset access</div>
            </div>
          </div>

          <h1>Password reset</h1>
          <p class="auth-subtitle">Your password has been updated.</p>
          {success_block}

          <div class="auth-actions">
            <a class="btn btn-primary" href="{_with_tenant('/login')}">Sign in</a>
            <a class="btn" href="/">Home</a>
          </div>
        </div>
        """
        return _render_auth_page(inner, "Reset password")

    inner = f"""
    <div class="auth-card">
      <div class="auth-brand">
        <div class="brand-left">
          <div class="brand-name">ChurchOps</div>
          <div class="brand-tag">Reset access</div>
        </div>
      </div>

      <h1>Set a new password</h1>
      <p class="auth-subtitle">
        Choose a strong password. This link expires automatically.
      </p>

      {error_block}
      {success_block}

      <form method="post" autocomplete="on">
        <input type="hidden" name="csrf_token" value="{csrf}">

        <div class="form-row">
          <label for="password">New password</label>
          <div class="password-wrap">
            <input id="password" name="password" type="password" autocomplete="new-password" required>
            <button class="pw-toggle" id="pwToggle" type="button">Show</button>
          </div>
        </div>

        <div class="form-row">
          <label for="password2">Confirm new password</label>
          <div class="password-wrap">
            <input id="password2" name="password2" type="password" autocomplete="new-password" required>
            <button class="pw-toggle" id="pwToggle2" type="button">Show</button>
          </div>
        </div>

        <div class="auth-actions">
          <button class="btn btn-primary" type="submit">Update password</button>
          <a class="btn" href="{_with_tenant('/login')}">Cancel</a>
        </div>
      </form>
    </div>
    """
    return _render_auth_page(inner, "Reset password")


# ---------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    username = ""

    if current_user.is_authenticated:
        return redirect("/")

    nxt = (request.args.get("next") or request.form.get("next") or "/app").strip()
    if not nxt.startswith("/"):
        nxt = "/app"
    tenant_from_next = _tenant_slug_from_next(nxt)


    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        user = authenticate(username, password)
        if user is None:
            error = "Invalid username or password."
        else:
            login_user(user)
            next_url = request.args.get("next") or request.form.get("next") or "/app"
            return redirect(next_url)   

    error_block = f'<p class="auth-error">{Markup.escape(error)}</p>' if error else ""
    csrf = generate_csrf()

    reg_disabled = (request.args.get("reg") or "").strip().lower() == "disabled"
    reg_disabled_block = ""
    if reg_disabled:
        reg_disabled_block = '<p class="auth-success">Registration is disabled. Contact your admin.</p>'

    forgot_link = _with_tenant("/forgot-password")
    register_link = _with_tenant("/register")
    create_user_link = "/login?next=/admin/users"

    register_block = ""
    if not _is_prod():
        register_block = f"""
        <p class="auth-switch">
          New to ChurchOps?
          <a href="{register_link}">Register a new account</a>.
        </p>
        """

    inner = f"""
    <div class="auth-card">
      <div class="auth-brand">
        <div class="brand-left">
          <div class="brand-name">ChurchOps</div>
          <div class="brand-tag">Church management made simple</div>
        </div>
      </div>

      <h1>Sign in</h1>
      <p class="auth-subtitle">
        Use your ChurchOps account (Admin, Pastor, or approved HOD/Minister).
      </p>

      {_tenant_badge_html()}

      {reg_disabled_block}
      {error_block}

      <form method="post" autocomplete="on">
        <input type="hidden" name="csrf_token" value="{csrf}">

        <div class="form-row">
          <label for="username">Username</label>
          <input
            id="username"
            name="username"
            type="text"
            value="{Markup.escape(username)}"
            autocomplete="username"
            required
            autofocus
          />
        </div>

        <div class="form-row">
          <label for="password">Password</label>
          <div class="password-wrap">
            <input
              id="password"
              name="password"
              type="password"
              autocomplete="current-password"
              required
            />
            <button class="pw-toggle" id="pwToggle" type="button">Show</button>
          </div>
        </div>

        <div class="auth-actions">
          <button class="btn btn-primary" type="submit">Sign in</button>
          <a class="btn" href="/">Cancel</a>
        </div>
      </form>

      <p class="auth-switch">
        <a href="{forgot_link}">Forgot your password?</a>
      </p>

      {register_block}

      <p class="auth-switch">
        Super Admin?
        <a href="{create_user_link}">Create tenant users</a>.
      </p>
    </div>
    """
    return _render_auth_page(inner, "Sign in")


# ---------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
  # --------------------------------------------
    # Self-registration policy:
    # - PROD: disabled everywhere
    # - Non-demo tenants: disabled (admin-created only)
    # - Only demo tenant can self-register (DEV)
    # --------------------------------------------
    env = (os.environ.get("CHURCHOPS_ENV", "") or "").lower()
    tenant_slug = _current_tenant_slug()

    if env in ("prod", "production") or tenant_slug != "demo":
        csrf = generate_csrf()
        inner = f"""
        <div class="auth-card">
          <div class="auth-brand">
            <div class="brand-left">
              <div class="brand-name">ChurchOps</div>
              <div class="brand-tag">Registration</div>
            </div>
          </div>

          <h1>Registration disabled</h1>
          <p class="auth-subtitle">
            New accounts can only be created by an admin for this tenant.
          </p>

          <div class="auth-actions">
            <a class="btn btn-primary" href="/login">Back to sign in</a>
            <a class="btn" href="/forgot-password">Forgot password?</a>
          </div>

          <p class="auth-hint">
            Contact your church admin to be added.
          </p>
        </div>
        """
        return _render_auth_page(inner, "Registration disabled")
        
    if _is_prod():
        return redirect(_with_tenant("/login?reg=disabled"))

    error = None
    username = ""
    email = ""

    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        role = (request.form.get("role") or "admin").strip().lower()
        department = (request.form.get("department") or "").strip()

        try:
            if not username:
                raise ValueError("Username is required")

            if not password:
                raise ValueError("Password is required")

            if role == "super_admin":
                raise ValueError("Invalid role")

            t = _current_tenant_row()
            if not t:
                raise ValueError("Tenant not found")

            existing = User.query.filter_by(username=username, tenant_id=t.id).first()
            if existing:
                raise ValueError("Username already exists")

            dept_value = department if role in ("hod", "minister") else ""

            new_user = User(
                tenant_id=t.id,
                username=username,
                password_hash=generate_password_hash(password),
                role=role,
                department=dept_value,
            )
            # multi-role (best effort)
            try:
                rid = _ensure_role_row(int(t.id), role)
                if rid is not None:
                    new_user.role_id = int(rid)
                    try:
                        rr = Role.query.get(int(rid))
                        if rr:
                            new_user.roles = [rr]
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                if email and hasattr(new_user, "email"):
                    setattr(new_user, "email", email)
            except Exception:
                pass

            db.session.add(new_user)
            db.session.commit()

            return redirect(_with_tenant("/login"))

        except ValueError as e:
            error = str(e)

    error_block = f'<p class="auth-error">{Markup.escape(error)}</p>' if error else ""
    csrf = generate_csrf()

    inner = f"""
    <div class="auth-card">
      <div class="auth-brand">
        <div class="brand-left">
          <div class="brand-name">ChurchOps</div>
          <div class="brand-tag">Create your account</div>
        </div>
      </div>

      <h1>Create account</h1>
      <p class="auth-subtitle">Register a new ChurchOps account.</p>

      {_tenant_badge_html()}

      {error_block}

      <form method="post" autocomplete="on">
        <input type="hidden" name="csrf_token" value="{csrf}">

        <div class="form-row">
          <label for="username">Username</label>
          <input id="username" name="username" value="{Markup.escape(username)}" required autofocus>
        </div>

        <div class="form-row">
          <label for="email">Email (for password reset)</label>
          <input id="email" name="email" type="email" value="{Markup.escape(email)}" placeholder="name@example.com" autocomplete="email">
        </div>

        <div class="form-row">
          <label for="password">Password</label>
          <div class="password-wrap">
            <input id="password" name="password" type="password" autocomplete="new-password" required>
            <button class="pw-toggle" id="pwToggle" type="button">Show</button>
          </div>
        </div>

        <div class="form-row">
          <label for="role">Role</label>
          <select id="role" name="role" required>
            <option value="admin">Admin</option>
            <option value="pastor">Pastor</option>
            <option value="hod">Head of Department</option>
            <option value="minister">Minister</option>
          </select>
        </div>

        <div class="form-row">
          <label for="department">Department (required for HOD / Minister)</label>
          <input id="department" name="department" placeholder="Choir, Ushering, Children...">
        </div>

        <div class="auth-actions">
          <button type="submit" class="btn btn-primary">Register</button>
          <a class="btn" href="{_with_tenant('/login')}">Cancel</a>
        </div>
      </form>

      <p class="auth-switch">
        Already have an account?
        <a href="{_with_tenant('/login')}">Sign in</a>.
      </p>
    </div>
    """
    return _render_auth_page(inner, "Create account")


# ---------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------
@auth_bp.route("/logout")
def logout():
    # Do NOT pin tenant in session. Just send tenant users back to a tenant-aware login URL.
    tenant_slug = ""
    try:
        if current_user.is_authenticated and getattr(current_user, "tenant_id", None):
            try:
                tenant_slug = str(current_user.tenant.slug).strip().lower()  # type: ignore[attr-defined]
            except Exception:
                t = Tenant.query.filter_by(id=int(current_user.tenant_id)).first()  # type: ignore[arg-type]
                tenant_slug = str(t.slug).strip().lower() if t else ""
    except Exception:
        tenant_slug = ""

    if current_user.is_authenticated:
        logout_user()

    if tenant_slug:
        return redirect(f"/login?tenant={quote_plus(tenant_slug)}")
    return redirect("/login")
