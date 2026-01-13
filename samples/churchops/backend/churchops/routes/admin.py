# backend/churchops/routes/admin.py

from __future__ import annotations

import os
import secrets
from datetime import datetime
from io import StringIO
import csv

from flask import (
    Blueprint,
    render_template,
    abort,
    request,
    redirect,
    url_for,
    flash,
    Response,
    session,
    current_app,
)
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash

from churchops.layout import build_nav, wrap_page
from churchops.services.emailer import send_password_reset_email
from itsdangerous import URLSafeTimedSerializer

from ..models import DemoRequest, Tenant, User, Role, db

# ✅ tenant storage (multi-tenant context)
try:
    # preferred: a real module you created in the repo
    from churchops import tenant_storage as _tenant_storage  # type: ignore
except Exception:  # pragma: no cover
    _tenant_storage = None  # type: ignore


admin_bp = Blueprint("admin", __name__)

# --- Role pills CSS (used by /admin/users create/edit + dashboard) ---
role_pills_style = """
<style>
  .role-pills {
    display:flex;
    flex-wrap:wrap;
    gap:10px;
    margin-top:8px;
  }
  .role-pill {
    display:inline-flex;
    align-items:center;
    gap:8px;
    padding:8px 12px;
    border:1px solid rgba(255,255,255,0.14);
    border-radius:999px;
    background:rgba(255,255,255,0.04);
    cursor:pointer;
    user-select:none;
    line-height:1;
  }
  .role-pill input {
    width:16px;
    height:16px;
    accent-color:#4f46e5;
    cursor:pointer;
  }
  .role-pill:hover {
    background:rgba(255,255,255,0.06);
  }
  .role-pill.disabled {
    opacity:0.45;
    pointer-events:none;
  }
  .role-pill .tag {
    font-size:12px;
    opacity:0.85;
  }
</style>
"""



# -----------------------------
# Role Pills UI (multi-role)
# -----------------------------
_ROLE_PILLS_CSS = """
.role-pills{display:flex;flex-wrap:wrap;gap:8px;padding:10px;border:1px solid #e5e7eb;border-radius:12px;background:#f9fafb}
.role-pill{position:relative;display:inline-flex;align-items:center}
.role-pill input{position:absolute;opacity:0;pointer-events:none}
.role-pill span{display:inline-flex;align-items:center;gap:6px;padding:8px 12px;border-radius:999px;border:1px solid #d1d5db;background:#fff;font-size:12px;cursor:pointer;user-select:none}
.role-pill input:checked + span{background:#111827;color:#fff;border-color:#111827}
.role-pill span:hover{border-color:#9ca3af}
.role-pill.disabled span{opacity:.45;cursor:not-allowed}
"""


def _ensure_default_roles_for_tenant(tenant_id: int) -> None:
    """Ensure a baseline set of roles exists for a tenant."""
    try:
        if Role.query.filter(Role.tenant_id == int(tenant_id)).count() > 0:
            return
    except Exception:
        return

    defaults = [
        ("admin", "Admin"),
        ("pastor", "Pastor"),
        ("hod", "HOD"),
        ("minister", "Minister"),
        ("viewer", "Viewer"),
    ]

    try:
        for key, name in defaults:
            db.session.add(Role(tenant_id=int(tenant_id), key=key, name=name, is_system=True))
        db.session.commit()
    except Exception:
        try:
            db.session.rollback()
        except Exception:
            pass


def _available_roles_for_tenant(tenant_id: int) -> list[tuple[str, str]]:
    _ensure_default_roles_for_tenant(int(tenant_id))
    try:
        rows = (
            Role.query.filter(Role.tenant_id == int(tenant_id))
            .order_by(Role.is_system.desc(), Role.name.asc())
            .all()
        )
        out: list[tuple[str, str]] = []
        for r in rows:
            k = (getattr(r, "key", "") or "").strip()
            n = (getattr(r, "name", "") or "").strip() or k
            if k:
                out.append((k, n))
        return out
    except Exception:
        return [("admin", "Admin"), ("pastor", "Pastor"), ("hod", "HOD"), ("minister", "Minister"), ("viewer", "Viewer")]


def _pick_primary_role(keys: list[str]) -> str:
    order = ["admin", "pastor", "hod", "minister", "viewer"]
    s = [(k or "").strip().lower() for k in (keys or []) if (k or "").strip()]
    if not s:
        return "viewer"
    for k in order:
        if k in s:
            return k
    return s[0]


def _render_role_pills(available: list[tuple[str, str]], selected: set[str], include_super_admin: bool = False) -> str:
    sel = {((x or "").strip().lower()) for x in (selected or set()) if (x or "").strip()}
    parts: list[str] = []
    parts.append(f'<div class="role-pills">')

    if include_super_admin:
        checked = "checked" if "super_admin" in sel else ""
        parts.append(
            f'<label class="role-pill"><input id="role-super-admin" type="checkbox" name="roles" value="super_admin" {checked}><span>Super Admin</span></label>'
        )

    for key, name in available:
        k = (key or "").strip().lower()
        if not k:
            continue
        checked = "checked" if k in sel else ""
        parts.append(
            f'<label class="role-pill"><input type="checkbox" name="roles" value="{k}" {checked}><span>{name}</span></label>'
        )

    parts.append("</div>")

    if include_super_admin:
        parts.append(
            """
<script>
(function(){
  const sa = document.getElementById('role-super-admin');
  if(!sa) return;
  const others = document.querySelectorAll('.role-pills input[name="roles"]:not(#role-super-admin)');
  function sync(){
    const on = !!sa.checked;
    others.forEach(cb=>{
      const lbl = cb.closest('label');
      if(on){
        cb.checked = false;
        cb.disabled = true;
        if(lbl) lbl.classList.add('disabled');
      } else {
        cb.disabled = false;
        if(lbl) lbl.classList.remove('disabled');
      }
    });
  }
  sa.addEventListener('change', sync);
  sync();
})();
</script>
""".strip()
        )

    return "\n".join(parts)



# -----------------------------
# Password reset email helpers
# -----------------------------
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


def _get_user_email(user: User) -> str:
    try:
        v = getattr(user, "email", None)
        return (v or "").strip().lower()
    except Exception:
        return ""


def _try_send_set_password_email(*, user: User, tenant_slug: str | None) -> str | None:
    """
    Returns a DEV reset url if SMTP isn't configured AND CHURCHOPS_SHOW_RESET_LINK=1 (non-prod).
    Otherwise returns None.
    """
    to_addr = _get_user_email(user)
    if not to_addr:
        return None

    token = _make_reset_token(user)
    reset_url = url_for("auth.reset_password", token=token, _external=True)

    try:
        send_password_reset_email(
            to_addr=to_addr,
            reset_url=reset_url,
            tenant_slug=(tenant_slug or None),
            username=getattr(user, "username", None),
        )
        return None
    except RuntimeError:
        # SMTP not configured
        env = (os.environ.get("CHURCHOPS_ENV", "") or "").lower()
        show_link = (os.environ.get("CHURCHOPS_SHOW_RESET_LINK", "0") == "1")
        if env not in ("prod", "production") and show_link:
            return reset_url
        return None
    except Exception:
        return None


# -----------------------------
# tenant_storage helpers (compat)
# -----------------------------
def _ts_get_active_tenant_slug() -> str | None:
    """
    Returns active tenant slug from tenant_storage if available,
    otherwise falls back to session keys.

    Priority:
      1) session["tenant"] (slug)  <-- matches __init__.py resolver
      2) if session has tenant_id/active_tenant_id (int), map to Tenant.slug
      3) if tenant_storage provides a slug getter, use it
    """
    # 1) Preferred key used by __init__.py
    try:
        s = (session.get("tenant") or "").strip()
        if s:
            return str(s).strip().lower()
    except Exception:
        pass

    # 2) Map legacy int -> slug
    tid = session.get("tenant_id") or session.get("active_tenant_id")
    try:
        if tid is not None and str(tid).isdigit():
            t = Tenant.query.get(int(tid))
            if t and t.slug:
                return str(t.slug).strip().lower()
    except Exception:
        pass

    # 3) Try tenant_storage (best-effort)
    if _tenant_storage is not None:
        for fn_name in ("get_tenant_slug", "get_active_tenant_slug", "tenant_slug"):
            fn = getattr(_tenant_storage, fn_name, None)
            if callable(fn):
                try:
                    v = fn(session=session, current_user=current_user)  # type: ignore[arg-type]
                except TypeError:
                    try:
                        v = fn(session)  # type: ignore[misc]
                    except Exception:
                        v = None
                except Exception:
                    v = None

                if v:
                    return str(v).strip().lower()

    return None


def _ts_set_active_tenant_slug(slug: str) -> None:
    """
    Sets the active tenant for super_admin switching.

    CRITICAL FIX:
      - __init__.py reads session["tenant"] (slug), NOT tenant_id (int)
      - so we MUST set session["tenant"] = <slug>

    We still also set legacy keys (tenant_id, active_tenant_id) for backward compat.
    """
    s = (slug or "").strip().lower()
    if not s:
        return

    # Best-effort call into tenant_storage (do NOT return early)
    if _tenant_storage is not None:
        for fn_name in ("set_tenant_slug", "set_active_tenant_slug", "set_active_tenant"):
            fn = getattr(_tenant_storage, fn_name, None)
            if callable(fn):
                try:
                    fn(session=session, current_user=current_user, tenant_slug=s)  # type: ignore[arg-type]
                    break
                except TypeError:
                    try:
                        fn(session, s)  # type: ignore[misc]
                        break
                    except Exception:
                        pass
                except Exception:
                    pass

    # ✅ This is what your resolver uses
    session["tenant"] = s

    # Legacy int keys (optional, but keep them so other old code keeps working)
    try:
        t = Tenant.query.filter_by(slug=s).first()
        if t:
            session["tenant_id"] = int(t.id)
            session["active_tenant_id"] = int(t.id)
    except Exception:
        pass

    session.modified = True


# -----------------------------
# Admin guard
# -----------------------------
def _require_admin() -> None:
    # allow admin + super_admin
    try:
        role = (getattr(current_user, "role", None) or "").strip().lower()
        if role in {"admin", "super_admin"}:
            return
        if bool(getattr(current_user, "is_admin", False)) or bool(getattr(current_user, "is_super_admin", False)):
            return
    except Exception:
        pass

    abort(403)


def _is_super_admin() -> bool:
    try:
        role = (getattr(current_user, "role", None) or "").strip().lower()
        return role == "super_admin" or bool(getattr(current_user, "is_super_admin", False))
    except Exception:
        return False


def _effective_tenant_for_admin() -> Tenant | None:
    """
    Tenant context for admin operations:
      - super_admin: use active tenant slug from session (picked in Tenants page)
      - tenant admin: use current_user.tenant_id
    """
    if _is_super_admin():
        slug = _ts_get_active_tenant_slug()
        if not slug:
            return None
        return Tenant.query.filter_by(slug=slug).first()

    try:
        tid = getattr(current_user, "tenant_id", None)
    except Exception:
        tid = None

    if not tid:
        return None

    try:
        return Tenant.query.get(int(tid))
    except Exception:
        return None


def _require_effective_tenant_or_redirect() -> Tenant | None:
    t = _effective_tenant_for_admin()
    if t:
        return t

    if _is_super_admin():
        flash("No active tenant selected. Go to Tenants and click Use.", "error")
        return None

    flash("Your account is not attached to a tenant. Contact Super Admin.", "error")
    return None


def _build_demo_request_query():
    q = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "").strip()
    date_from = (request.args.get("from") or "").strip()
    date_to = (request.args.get("to") or "").strip()

    qry = DemoRequest.query

    if status in {"new", "contacted", "scheduled", "closed"}:
        qry = qry.filter(DemoRequest.status == status)

    if q:
        like = f"%{q}%"
        qry = qry.filter(
            (DemoRequest.name.ilike(like))
            | (DemoRequest.email.ilike(like))
            | (DemoRequest.church.ilike(like))
            | (DemoRequest.message.ilike(like))
        )

    def _parse(d: str):
        try:
            return datetime.strptime(d, "%Y-%m-%d")
        except Exception:
            return None

    df = _parse(date_from)
    dt = _parse(date_to)

    if df:
        qry = qry.filter(DemoRequest.created_at >= df)
    if dt:
        qry = qry.filter(DemoRequest.created_at < dt.replace(hour=23, minute=59, second=59))

    return qry, {"q": q, "status": status, "from": date_from, "to": date_to}


def _active_tenant_badge_html() -> str:
    if not _is_super_admin():
        # tenant admins: show which tenant they belong to (if any)
        t = _effective_tenant_for_admin()
        if not t:
            return ""
        return f"""
<div class="co-flash co-flash-success" style="margin: 0 0 12px 0;">
  <strong>Tenant:</strong> <b>{t.name}</b>
  <span style="margin-left:8px;color:#6b7280;font-size:12px;">(slug: {t.slug})</span>
</div>
""".strip()

    slug = _ts_get_active_tenant_slug()
    if not slug:
        return """
<div class="co-flash co-flash-warning" style="margin: 0 0 12px 0;">
  <strong>Warning:</strong> No active tenant selected. Use <b>Tenants</b> to pick one.
</div>
""".strip()

    t = Tenant.query.filter_by(slug=slug).first()
    label = t.name if t else slug
    return f"""
<div class="co-flash co-flash-success" style="margin: 0 0 12px 0;">
  <strong>Super Admin:</strong> Active tenant = <b>{label}</b>
  <span style="margin-left:8px;color:#6b7280;font-size:12px;">(slug: {slug})</span>
</div>
""".strip()


# -----------------------------
# Admin Dashboard
# -----------------------------
@admin_bp.get("/admin")
@login_required
def admin_root():
    _require_admin()
    return redirect(url_for("admin.admin_dashboard"))


@admin_bp.get("/admin/dashboard")
@login_required
def admin_dashboard():
    _require_admin()

    super_tools = ""
    if _is_super_admin():
        super_tools = """
      <a class="btn" href="/admin/tenants">Tenants</a>
""".rstrip()

    badge = _active_tenant_badge_html()

    # Users button for BOTH super_admin and tenant admins
    users_btn = '<a class="btn" href="/admin/users">Users</a>'

    body_html = f"""
<div class="page-container">
  {role_pills_style}
  <div class="page-card" style="max-width: 860px; margin: 0 auto;">
    <h1 style="margin:0 0 8px 0;">Admin Dashboard</h1>
    <p class="subtitle" style="margin:0;">
      System administration, access control, and demo requests.
    </p>

    <div style="margin-top:16px;">
      {badge}
    </div>

    <div style="margin-top:18px;display:flex;gap:12px;flex-wrap:wrap;">
      <a class="btn btn-primary" href="/admin/demo-requests">Demo Requests</a>
      {users_btn}
      <a class="btn" href="/settings/access-control">Access Control</a>
      <a class="btn" href="/settings/backup">Backup</a>
      {super_tools}
    </div>

    {"<p style='margin-top:12px;color:#6b7280;font-size:13px;'>Super Admin can manage tenants and choose an active tenant context.</p>" if _is_super_admin() else ""}
  </div>
</div>
""".strip()

    return wrap_page("Admin Dashboard – ChurchOps", "admin", body_html)


# -----------------------------
# Tenants (Super Admin)
# -----------------------------
@admin_bp.get("/admin/tenants")
@login_required
def tenants_list():
    _require_admin()
    if not _is_super_admin():
        abort(403)

    tenants = Tenant.query.order_by(Tenant.created_at.desc()).all()
    active_slug = _ts_get_active_tenant_slug()

    rows = []
    for t in tenants:
        is_active = (active_slug or "") == (t.slug or "").lower()
        rows.append(
            f"""
<tr>
  <td><b>{t.name}</b><br><span style="color:#6b7280;font-size:12px;">slug: {t.slug}</span></td>
  <td style="text-align:center;">{"✅" if t.is_demo else "—"}</td>
  <td style="text-align:center;">{"<span class='badge' style='padding:3px 8px;border-radius:999px;border:1px solid #e5e7eb;'>Active</span>" if is_active else ""}</td>
  <td style="text-align:right;white-space:nowrap;">
    <a class="btn" href="/admin/tenants/switch/{t.id}">Use</a>
    <a class="btn" href="/admin/tenants/edit/{t.id}">Edit</a>
  </td>
</tr>
""".strip()
        )

    body_html = f"""
<div class="page-container">
  {role_pills_style}
  <div class="page-card" style="max-width: 980px; margin: 0 auto;">
    <h1 style="margin:0 0 10px 0;">Tenants</h1>
    <p class="subtitle" style="margin:0 0 14px 0;color:#6b7280;">
      Super Admin: create tenants and switch the active tenant context.
    </p>

    {_active_tenant_badge_html()}

    <form method="post" action="/admin/tenants/create" style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin:14px 0 18px 0;">
      <div style="min-width:220px;flex:1;">
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Tenant name</label>
        <input name="name" required class="input" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div style="min-width:220px;flex:1;">
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Slug (unique)</label>
        <input name="slug" required class="input" placeholder="e.g. rccg-por" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Demo?</label>
        <label style="display:flex;align-items:center;gap:8px;">
          <input type="checkbox" name="is_demo">
          <span style="color:#111827;">Yes</span>
        </label>
      </div>
      <button type="submit" class="btn btn-primary">Create tenant</button>
    </form>

    <div style="overflow:auto;border:1px solid #e5e7eb;border-radius:12px;">
      <table style="width:100%;border-collapse:collapse;">
        <thead>
          <tr style="background:#f9fafb;">
            <th style="text-align:left;padding:10px;border-bottom:1px solid #e5e7eb;">Tenant</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Demo</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Active</th>
            <th style="text-align:right;padding:10px;border-bottom:1px solid #e5e7eb;">Actions</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows) if rows else "<tr><td colspan='4' style='padding:12px;color:#6b7280;'>No tenants yet.</td></tr>"}
        </tbody>
      </table>
    </div>

    <div style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap;">
      <a class="btn" href="/admin/dashboard">Back to dashboard</a>
    </div>
  </div>
</div>
""".strip()

    return wrap_page("Tenants – ChurchOps", "admin", body_html)


@admin_bp.post("/admin/tenants/create")
@login_required
def tenants_create():
    _require_admin()
    if not _is_super_admin():
        abort(403)

    name = (request.form.get("name") or "").strip()
    slug = (request.form.get("slug") or "").strip()
    is_demo = bool(request.form.get("is_demo"))

    if not name or not slug:
        flash("Name and slug are required.", "error")
        return redirect("/admin/tenants")

    exists = Tenant.query.filter(Tenant.slug == slug).first()
    if exists:
        flash("Slug already exists. Choose a unique slug.", "error")
        return redirect("/admin/tenants")

    t = Tenant(slug=slug, name=name, is_demo=is_demo)
    db.session.add(t)
    db.session.commit()

    flash("Tenant created.", "success")
    return redirect("/admin/tenants")


@admin_bp.get("/admin/tenants/switch/<int:tenant_id>")
@login_required
def tenants_switch(tenant_id: int):
    _require_admin()
    if not _is_super_admin():
        abort(403)

    t = Tenant.query.get_or_404(tenant_id)

    # ✅ FIX: set session["tenant"] = slug (this is what __init__.py reads)
    _ts_set_active_tenant_slug(t.slug)

    flash(f"Active tenant set to: {t.name}", "success")
    return redirect("/admin/tenants")


@admin_bp.get("/admin/tenants/edit/<int:tenant_id>")
@login_required
def tenants_edit_page(tenant_id: int):
    _require_admin()
    if not _is_super_admin():
        abort(403)

    t = Tenant.query.get_or_404(tenant_id)

    body_html = f"""
<div class="page-container">
  {role_pills_style}
  <div class="page-card" style="max-width: 760px; margin: 0 auto;">
    <h1 style="margin:0 0 10px 0;">Edit tenant</h1>
    <p class="subtitle" style="margin:0 0 14px 0;color:#6b7280;">
      Update name/demo flag. Slug is kept stable.
    </p>

    <form method="post" action="/admin/tenants/edit/{t.id}">
      <div style="margin-bottom:12px;">
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Name</label>
        <input name="name" required value="{t.name}" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>

      <div style="margin-bottom:14px;">
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Slug</label>
        <input value="{t.slug}" disabled style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;background:#f9fafb;">
      </div>

      <label style="display:flex;align-items:center;gap:8px;margin-bottom:16px;">
        <input type="checkbox" name="is_demo" {"checked" if t.is_demo else ""}>
        <span>Demo tenant</span>
      </label>

      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <button type="submit" class="btn btn-primary">Save</button>
        <a class="btn" href="/admin/tenants">Cancel</a>
      </div>
    </form>
  </div>
</div>
""".strip()

    return wrap_page("Edit tenant – ChurchOps", "admin", body_html)


@admin_bp.post("/admin/tenants/edit/<int:tenant_id>")
@login_required
def tenants_edit_save(tenant_id: int):
    _require_admin()
    if not _is_super_admin():
        abort(403)

    t = Tenant.query.get_or_404(tenant_id)

    name = (request.form.get("name") or "").strip()
    is_demo = bool(request.form.get("is_demo"))

    if not name:
        flash("Name is required.", "error")
        return redirect(f"/admin/tenants/edit/{t.id}")

    t.name = name
    t.is_demo = is_demo
    db.session.commit()

    flash("Tenant updated.", "success")
    return redirect("/admin/tenants")


# -----------------------------
# Users (Super Admin + Tenant Admin)
# -----------------------------
@admin_bp.get("/admin/users")
@login_required
def users_list():
    _require_admin()

    # Hotfix: ensure defined on all code paths (prevents UnboundLocalError)
    roles_pills_html = ""

    # Tenant Admin view (scoped)
    if not _is_super_admin():
        t = _require_effective_tenant_or_redirect()
        if not t:
            return redirect("/admin/dashboard")

        users = User.query.filter(User.tenant_id == t.id).order_by(User.id.desc()).limit(300).all()

        available_roles = _available_roles_for_tenant(int(t.id))
        roles_pills_html = _render_role_pills(available_roles, selected=set(), include_super_admin=False)
        role_pills_style = f"<style>{_ROLE_PILLS_CSS}</style>"

        rows = []
        for u in users:
            email = _get_user_email(u)

            # tenant admins can delete users in their tenant, but not themselves, and never super_admin
            can_delete = True
            if int(getattr(u, "id", 0) or 0) == int(getattr(current_user, "id", 0) or 0):
                can_delete = False
            if (getattr(u, "role", "") or "").strip().lower() == "super_admin":
                can_delete = False

            del_btn = ""
            if can_delete:
                del_btn = f"""
<form method="post" action="/admin/users/delete/{u.id}" style="display:inline;" onsubmit="return confirm('Delete user {u.username}?');">
  <button class="btn" type="submit">Delete</button>
</form>
""".strip()

            rows.append(
                f"""
<tr>
  <td><b>{u.username}</b><br><span style="color:#6b7280;font-size:12px;">id: {u.id}</span></td>
  <td style="text-align:center;">{(u.role or "")}</td>
  <td style="text-align:center;">{(u.department or "")}</td>
  <td style="text-align:center;">{email}</td>
  <td style="text-align:right;white-space:nowrap;display:flex;gap:8px;justify-content:flex-end;align-items:center;">
    <a class="btn" href="/admin/users/edit/{u.id}">Edit</a>
    {del_btn}
  </td>
</tr>
""".strip()
            )

        body_html = f"""
<div class="page-container">
  {role_pills_style}
  <div class="page-card" style="max-width: 1040px; margin: 0 auto;">
    <h1 style="margin:0 0 10px 0;">Users</h1>
    <p class="subtitle" style="margin:0 0 14px 0;color:#6b7280;">
      Manage users for <b>{t.name}</b>.
    </p>

    {_active_tenant_badge_html()}

    <form method="post" action="/admin/users/create" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;align-items:end;margin:14px 0 18px 0;">
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Username</label>
        <input name="username" required style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Email (required)</label>
        <input name="email" required type="email" placeholder="name@example.com" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Roles</label>
        {roles_pills_html}
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Department (optional)</label>
        <input name="department" placeholder="finance / ushering / ..." style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>

      <div style="grid-column:1/-1;display:flex;gap:10px;flex-wrap:wrap;margin-top:6px;">
        <button type="submit" class="btn btn-primary">Create user</button>
        <a class="btn" href="/admin/dashboard">Back to dashboard</a>
      </div>

      <div style="grid-column:1/-1;color:#6b7280;font-size:12px;margin-top:-6px;">
        A “Set password” link will be emailed to the user.
      </div>
    </form>

    <div style="overflow:auto;border:1px solid #e5e7eb;border-radius:12px;">
      <table style="width:100%;border-collapse:collapse;">
        <thead>
          <tr style="background:#f9fafb;">
            <th style="text-align:left;padding:10px;border-bottom:1px solid #e5e7eb;">User</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Role</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Department</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Email</th>
            <th style="text-align:right;padding:10px;border-bottom:1px solid #e5e7eb;">Actions</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows) if rows else "<tr><td colspan='5' style='padding:12px;color:#6b7280;'>No users found.</td></tr>"}
        </tbody>
      </table>
    </div>
  </div>
</div>
""".strip()

        return wrap_page("Users – ChurchOps", "admin", body_html)

    # Super Admin view (global)
    tenants = Tenant.query.order_by(Tenant.name.asc()).all()
    users = User.query.order_by(User.id.desc()).limit(300).all()

    super_admin_count = 0
    try:
        super_admin_count = int(User.query.filter(User.role == "super_admin").count())
    except Exception:
        super_admin_count = 0

    tenant_opts = ['<option value="">(global / none)</option>']
    for t in tenants:
        tenant_opts.append(f'<option value="{t.id}">{t.name} ({t.slug})</option>')
    tenant_opts_html = "\n".join(tenant_opts)


    # Super Admin create form role pills (global / tenant-agnostic)
    # We show Super Admin + baseline roles. If a tenant is active, we use that tenant's role catalog.
    role_pills_style = f"<style>{_ROLE_PILLS_CSS}</style>"
    active_t = _effective_tenant_for_admin()
    if active_t:
        available_roles = _available_roles_for_tenant(int(active_t.id))
    else:
        available_roles = [("admin","Admin"),("pastor","Pastor"),("hod","HOD"),("minister","Minister"),("viewer","Viewer")]
    roles_pills_html = _render_role_pills(available_roles, selected=set(), include_super_admin=True)

    rows = []
    for u in users:
        tname = u.tenant.name if u.tenant else "GLOBAL"
        tslug = u.tenant.slug if u.tenant else "-"
        email = _get_user_email(u)

        uid = int(getattr(u, "id", 0) or 0)
        cur_uid = int(getattr(current_user, "id", 0) or 0)
        urole = (getattr(u, "role", "") or "").strip().lower()

        can_delete = True
        if uid == cur_uid:
            can_delete = False
        if urole == "super_admin" and super_admin_count <= 1:
            can_delete = False

        del_btn = ""
        if can_delete:
            del_btn = f"""
<form method="post" action="/admin/users/delete/{u.id}" style="display:inline;" onsubmit="return confirm('Delete user {u.username}?');">
  <button class="btn" type="submit">Delete</button>
</form>
""".strip()

        rows.append(
            f"""
<tr>
  <td><b>{u.username}</b><br><span style="color:#6b7280;font-size:12px;">id: {u.id}</span></td>
  <td style="text-align:center;">{(u.role or "")}</td>
  <td style="text-align:center;">{(u.department or "")}</td>
  <td style="text-align:center;">{email}</td>
  <td style="text-align:center;">{tname}<br><span style="color:#6b7280;font-size:12px;">{tslug}</span></td>
  <td style="text-align:right;white-space:nowrap;display:flex;gap:8px;justify-content:flex-end;align-items:center;">
    <a class="btn" href="/admin/users/edit/{u.id}">Edit</a>
    {del_btn}
  </td>
</tr>
""".strip()
        )
    

    body_html = f"""
<div class="page-container">
  {role_pills_style}
  <div class="page-card" style="max-width: 1200px; margin: 0 auto;">
    <h1 style="margin:0 0 10px 0;">Users</h1>
    <p class="subtitle" style="margin:0 0 14px 0;color:#6b7280;">
      Super Admin: create users, assign roles/departments, and attach users to a tenant.
    </p>

    {_active_tenant_badge_html()}

    <form method="post" action="/admin/users/create" style="display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;align-items:end;margin:14px 0 18px 0;">
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Username</label>
        <input name="username" required style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Email (recommended)</label>
        <input name="email" type="email" placeholder="name@example.com" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Password (optional)</label>
        <input name="password" type="password" placeholder="leave blank to email reset link" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Roles</label>
        {roles_pills_html}
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Department (optional)</label>
        <input name="department" placeholder="finance / ushering / ..." style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
      </div>
      <div>
        <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Tenant</label>
        <select name="tenant_id" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
          {tenant_opts_html}
        </select>
      </div>

      <div style="grid-column:1/-1;display:flex;gap:10px;flex-wrap:wrap;margin-top:6px;">
        <button type="submit" class="btn btn-primary">Create user</button>
        <a class="btn" href="/admin/dashboard">Back to dashboard</a>
      </div>

      <div style="grid-column:1/-1;color:#6b7280;font-size:12px;margin-top:-6px;">
        If password is blank and an email is provided, the user gets a “Set password” link.
      </div>
    </form>

    <div style="overflow:auto;border:1px solid #e5e7eb;border-radius:12px;">
      <table style="width:100%;border-collapse:collapse;">
        <thead>
          <tr style="background:#f9fafb;">
            <th style="text-align:left;padding:10px;border-bottom:1px solid #e5e7eb;">User</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Role</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Department</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Email</th>
            <th style="text-align:center;padding:10px;border-bottom:1px solid #e5e7eb;">Tenant</th>
            <th style="text-align:right;padding:10px;border-bottom:1px solid #e5e7eb;">Actions</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows) if rows else "<tr><td colspan='6' style='padding:12px;color:#6b7280;'>No users found.</td></tr>"}
        </tbody>
      </table>
    </div>
  </div>
</div>
""".strip()

    return wrap_page("Users – ChurchOps", "admin", body_html)


@admin_bp.post("/admin/users/create")
@login_required
def users_create():
    _require_admin()

    username = (request.form.get("username") or "").strip().lower()
    email = (request.form.get("email") or "").strip().lower()
    password = (request.form.get("password") or "").strip()
    roles = [r.strip().lower() for r in request.form.getlist("roles") if (r or "").strip()]
    department = (request.form.get("department") or "").strip()

    dept_allowed = any(r in {"hod", "minister"} for r in roles)
    if not dept_allowed:
        department = ""
    tenant_id_raw = (request.form.get("tenant_id") or "").strip()

    # Hotfix: ensure tenant_id exists on all code paths (prevents NameError)
    tenant_id = None

    if not username or not roles:
        flash("Username and at least one role are required.", "error")
        return redirect("/admin/users")

    # Tenant scoping + permission rules
    if _is_super_admin():
        tenant_id = None
        if tenant_id_raw:
            try:
                tenant_id = int(tenant_id_raw)
            except Exception:
                flash("Invalid tenant selection.", "error")
                return redirect("/admin/users")

        # Enforce: super_admin should be global (tenant_id NULL)
        if "super_admin" in roles:
            tenant_id = None
    else:
        t = _require_effective_tenant_or_redirect()
        if not t:
            return redirect("/admin/dashboard")

        # Tenant admins cannot create super_admin
        if "super_admin" in roles:
            flash("Tenant Admin cannot create super_admin users.", "error")
            return redirect("/admin/users")

        tenant_id = int(t.id)

        # Tenant admin flow: require email (so set-password works)
        if not email:
            flash("Email is required for tenant user creation.", "error")
            return redirect("/admin/users")

    # Per-tenant uniqueness (plus global usernames can exist alongside tenant usernames)
    existing = User.query.filter(User.username == username)
    if tenant_id is None:
        existing = existing.filter(User.tenant_id.is_(None))
    else:
        existing = existing.filter(User.tenant_id == tenant_id)
    if existing.first():
        flash("A user with that username already exists for that tenant.", "error")
        return redirect("/admin/users")

    # Require: either password OR email (to set password)
    if not password and not email:
        flash("Provide a password or an email (to send a set-password link).", "error")
        return redirect("/admin/users")

    # If no password provided, generate a temporary one (user will set a real password via link)
    if not password:
        password = secrets.token_urlsafe(18)

    if "super_admin" in roles:
        # Super Admin is exclusive
        roles = ["super_admin"]
        tenant_id = None
        department = ""

    primary_role = _pick_primary_role(roles)
    u = User(
        username=username,
        password_hash=generate_password_hash(password),
        role=primary_role,
        department=department or None,
        tenant_id=tenant_id,
    )

    # save email if model supports it
    try:
        if email and hasattr(User, "email"):
            setattr(u, "email", email)
    except Exception:
        pass


    # Sync multi-role assignments (create)
    try:
        if "super_admin" in roles:
            u.role = "super_admin"
            u.tenant_id = None
            try:
                u.roles = []
            except Exception:
                pass
            try:
                u.role_id = None
            except Exception:
                pass
        else:
            if tenant_id is not None:
                available_roles = _available_roles_for_tenant(int(tenant_id))
                role_rows = []
                for rk, _rn in available_roles:
                    if rk in set(roles):
                        rr = Role.query.filter_by(tenant_id=int(tenant_id), key=rk).first()
                        if rr:
                            role_rows.append(rr)
                try:
                    u.roles = role_rows
                except Exception:
                    pass

                try:
                    pr = Role.query.filter_by(tenant_id=int(tenant_id), key=(u.role or "").strip().lower()).first()
                    if pr:
                        u.role_id = int(pr.id)
                except Exception:
                    pass
    except Exception:
        pass

    db.session.add(u)
    db.session.commit()

    # Send set-password link if email exists
    dev_link: str | None = None
    try:
        tenant_slug = None
        if tenant_id is not None:
            t = Tenant.query.get(int(tenant_id))
            tenant_slug = (t.slug if t else None)
        dev_link = _try_send_set_password_email(user=u, tenant_slug=tenant_slug)
    except Exception:
        dev_link = None

    if email:
        if dev_link:
            flash(f"User created. DEV reset link: {dev_link}", "success")
        else:
            flash("User created. Set-password link sent (if email configured).", "success")
    else:
        flash("User created.", "success")

    return redirect("/admin/users")


@admin_bp.post("/admin/users/delete/<int:user_id>")
@login_required
def users_delete(user_id: int):
    _require_admin()

    u = User.query.get_or_404(user_id)

    # never allow deleting yourself
    try:
        if int(getattr(u, "id", 0) or 0) == int(getattr(current_user, "id", 0) or 0):
            flash("You cannot delete your own account.", "error")
            return redirect("/admin/users")
    except Exception:
        flash("Delete blocked.", "error")
        return redirect("/admin/users")

    target_role = (getattr(u, "role", "") or "").strip().lower()

    if _is_super_admin():
        # never allow deleting the last super_admin
        if target_role == "super_admin":
            try:
                cnt = int(User.query.filter(User.role == "super_admin").count())
            except Exception:
                cnt = 0
            if cnt <= 1:
                flash("Cannot delete the last super_admin.", "error")
                return redirect("/admin/users")
    else:
        # tenant admin: only within their tenant and never super_admin
        t = _require_effective_tenant_or_redirect()
        if not t:
            return redirect("/admin/dashboard")

        if int(getattr(u, "tenant_id", 0) or 0) != int(getattr(t, "id", 0) or 0):
            abort(403)

        if target_role == "super_admin":
            abort(403)

    db.session.delete(u)
    db.session.commit()
    flash("User deleted.", "success")
    return redirect("/admin/users")


@admin_bp.get("/admin/users/edit/<int:user_id>")
@login_required
def users_edit_page(user_id: int):
    _require_admin()

    u = User.query.get_or_404(user_id)
    user_email = _get_user_email(u)

    # tenant admins: can only edit within their tenant
    if not _is_super_admin():
        t = _require_effective_tenant_or_redirect()
        if not t:
            return redirect("/admin/dashboard")
        if u.tenant_id != t.id:
            abort(403)


        # Role pills (tenant admin)
        available_roles = _available_roles_for_tenant(int(t.id))
        selected: set[str] = set()
        try:
            if getattr(u, "role", None):
                selected.add((u.role or "").strip().lower())
        except Exception:
            pass
        try:
            for rr in (getattr(u, "roles", None) or []):
                k = (getattr(rr, "key", "") or "").strip().lower()
                if k:
                    selected.add(k)
        except Exception:
            pass
        roles_pills_html = _render_role_pills(available_roles, selected=selected, include_super_admin=False)
        role_pills_style = f"<style>{_ROLE_PILLS_CSS}</style>"

        body_html = f"""
<div class="page-container">
  {role_pills_style}
  <div class="page-card" style="max-width: 900px; margin: 0 auto;">
    <h1 style="margin:0 0 10px 0;">Edit user</h1>
    <p class="subtitle" style="margin:0 0 14px 0;color:#6b7280;">Update role, department, email, and optionally reset password.</p>

    {_active_tenant_badge_html()}

    <form method="post" action="/admin/users/edit/{u.id}">
      <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;">
        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Username</label>
          <input value="{u.username}" disabled style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;background:#f9fafb;">
        </div>

        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">New password (optional)</label>
          <input name="password" type="password" placeholder="leave blank to keep current" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
        </div>

        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Roles</label>
        {roles_pills_html}
        </div>

        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Department</label>
          <input name="department" value="{u.department or ""}" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
        </div>

        <div style="grid-column:1/-1;">
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Email</label>
          <input name="email" type="email" value="{user_email}" placeholder="name@example.com" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
          <p style="margin:8px 0 0 0;color:#6b7280;font-size:12px;">Used for password reset / set-password links.</p>
        </div>
      </div>

      <div style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap;">
        <button type="submit" class="btn btn-primary">Save</button>
        <a class="btn" href="/admin/users">Cancel</a>
      </div>
    </form>
  </div>
</div>
""".strip()

        return wrap_page("Edit user – ChurchOps", "admin", body_html)

    # super admin: edit any user
    tenants = Tenant.query.order_by(Tenant.name.asc()).all()

    tenant_opts = ['<option value="">(global / none)</option>']
    for t in tenants:
        sel = "selected" if u.tenant_id == t.id else ""
        tenant_opts.append(f'<option value="{t.id}" {sel}>{t.name} ({t.slug})</option>')
    tenant_opts_html = "\n".join(tenant_opts)


    # Role pills (super admin edit)
    role_pills_style = f"<style>{_ROLE_PILLS_CSS}</style>"
    selected: set[str] = set()
    try:
        if getattr(u, "role", None):
            selected.add((u.role or "").strip().lower())
    except Exception:
        pass
    try:
        for rr in (getattr(u, "roles", None) or []):
            k = (getattr(rr, "key", "") or "").strip().lower()
            if k:
                selected.add(k)
    except Exception:
        pass
    if (getattr(u, "role", "") or "").strip().lower() == "super_admin":
        selected = {"super_admin"}
    if getattr(u, "tenant_id", None):
        available_roles = _available_roles_for_tenant(int(u.tenant_id))
    else:
        available_roles = [("admin","Admin"),("pastor","Pastor"),("hod","HOD"),("minister","Minister"),("viewer","Viewer")]
    roles_pills_html = _render_role_pills(available_roles, selected=selected, include_super_admin=True)

    body_html = f"""
<div class="page-container">
  {role_pills_style}
  <div class="page-card" style="max-width: 900px; margin: 0 auto;">
    <h1 style="margin:0 0 10px 0;">Edit user</h1>
    <p class="subtitle" style="margin:0 0 14px 0;color:#6b7280;">Update role, department, tenant, email, and optionally reset password.</p>

    <form method="post" action="/admin/users/edit/{u.id}">
      <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;">
        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Username</label>
          <input value="{u.username}" disabled style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;background:#f9fafb;">
        </div>

        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">New password (optional)</label>
          <input name="password" type="password" placeholder="leave blank to keep current" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
        </div>

        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Roles</label>
        {roles_pills_html}
        </div>

        <div>
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Department</label>
          <input name="department" value="{u.department or ""}" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
        </div>

        <div style="grid-column:1/-1;">
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Email</label>
          <input name="email" type="email" value="{user_email}" placeholder="name@example.com" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
        </div>

        <div style="grid-column:1/-1;">
          <label style="display:block;font-size:12px;color:#6b7280;margin-bottom:4px;">Tenant</label>
          <select name="tenant_id" style="width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;">
            {tenant_opts_html}
          </select>
          <p style="margin:8px 0 0 0;color:#6b7280;font-size:12px;">
            Note: if role is <b>super_admin</b>, tenant will be forced to GLOBAL.
          </p>
        </div>
      </div>

      <div style="margin-top:14px;display:flex;gap:10px;flex-wrap:wrap;">
        <button type="submit" class="btn btn-primary">Save</button>
        <a class="btn" href="/admin/users">Cancel</a>
      </div>
    </form>
  </div>
</div>
""".strip()

    return wrap_page("Edit user – ChurchOps", "admin", body_html)


@admin_bp.post("/admin/users/edit/<int:user_id>")
@login_required
def users_edit_save(user_id: int):
    _require_admin()

    u = User.query.get_or_404(user_id)

    roles = [r.strip().lower() for r in request.form.getlist("roles") if (r or "").strip()]
    department = (request.form.get("department") or "").strip()
    password = (request.form.get("password") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    tenant_id_raw = (request.form.get("tenant_id") or "").strip()

    # Hotfix: ensure tenant_id exists on all code paths (prevents NameError)
    tenant_id = None

    if not _is_super_admin():
        t = _require_effective_tenant_or_redirect()
        if not t:
            return redirect("/admin/dashboard")

        if u.tenant_id != t.id:
            abort(403)

        if "super_admin" in roles:
            flash("Tenant Admin cannot set super_admin role.", "error")
            return redirect(f"/admin/users/edit/{u.id}")

        # tenant is fixed for tenant admin
        u.tenant_id = int(t.id)
        tenant_id = int(t.id)
    else:
        tenant_id = None
        if tenant_id_raw:
            try:
                tenant_id = int(tenant_id_raw)
            except Exception:
                flash("Invalid tenant selection.", "error")
                return redirect(f"/admin/users/edit/{u.id}")

        if "super_admin" in roles:
            tenant_id = None

        u.tenant_id = tenant_id

    # Department applies mainly to HOD/Minister
    dept_allowed = any(r in {"hod", "minister"} for r in roles)
    if not dept_allowed:
        department = ""

    if "super_admin" in roles:
        u.role = "super_admin"
        u.tenant_id = None
        try:
            u.roles = []
        except Exception:
            pass
        try:
            u.role_id = None
        except Exception:
            pass
    else:
        primary_role = _pick_primary_role(roles)
        u.role = primary_role
        u.department = department or None
        # sync tenant roles if tenant is set
        if u.tenant_id is not None:
            try:
                available_roles = _available_roles_for_tenant(int(u.tenant_id))
                role_rows = []
                for rk, _rn in available_roles:
                    if rk in set(roles):
                        rr = Role.query.filter_by(tenant_id=int(u.tenant_id), key=rk).first()
                        if rr:
                            role_rows.append(rr)
                try:
                    u.roles = role_rows
                except Exception:
                    pass

                try:
                    pr = Role.query.filter_by(tenant_id=int(u.tenant_id), key=(u.role or "").strip().lower()).first()
                    if pr:
                        u.role_id = int(pr.id)
                except Exception:
                    pass
            except Exception:
                pass

    # save email if model supports it
    try:
        if hasattr(User, "email"):
            setattr(u, "email", email or None)
    except Exception:
        pass

    # Sync multi-role assignments
    try:
        if "super_admin" in roles:
            # Exclusive super admin: global user, no tenant roles.
            u.role = "super_admin"
            u.tenant_id = None
            try:
                u.roles = []
            except Exception:
                pass
            try:
                u.role_id = None
            except Exception:
                pass
        else:
            if tenant_id is not None:
                available_roles = _available_roles_for_tenant(int(tenant_id))
                # map selected keys to Role rows
                role_rows = []
                for rk, _rn in available_roles:
                    if rk in set(roles):
                        rr = Role.query.filter_by(tenant_id=int(tenant_id), key=rk).first()
                        if rr:
                            role_rows.append(rr)
                try:
                    u.roles = role_rows
                except Exception:
                    pass

                # primary role_id (optional)
                try:
                    pr = Role.query.filter_by(tenant_id=int(tenant_id), key=(u.role or "").strip().lower()).first()
                    if pr:
                        u.role_id = int(pr.id)
                except Exception:
                    pass
    except Exception:
        pass

    if password:
        u.password_hash = generate_password_hash(password)

    db.session.commit()
    flash("User updated.", "success")
    return redirect("/admin/users")


# -----------------------------
# Demo Requests (List)
# -----------------------------
@admin_bp.get("/admin/demo-requests")
@login_required
def demo_requests():
    _require_admin()

    page = int(request.args.get("page") or 1)
    per_page = 25

    qry, filters = _build_demo_request_query()

    total = qry.count()
    rows = (
        qry.order_by(DemoRequest.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return render_template(
        "admin/demo_requests.html",
        nav_html=build_nav("admin"),
        active="admin",
        rows=rows,
        page=page,
        per_page=per_page,
        total=total,
        **filters,
    )


# -----------------------------
# Demo Request (View)
# -----------------------------
@admin_bp.get("/admin/demo-requests/<int:demo_id>")
@login_required
def demo_request_view(demo_id: int):
    _require_admin()
    row = DemoRequest.query.get_or_404(demo_id)
    return render_template(
        "admin/demo_request_view.html",
        nav_html=build_nav("admin"),
        active="admin",
        row=row,
    )


# -----------------------------
# Demo Request (Update Status)
# -----------------------------
@admin_bp.post("/admin/demo-requests/<int:demo_id>/status")
@login_required
def demo_request_update_status(demo_id: int):
    _require_admin()
    row = DemoRequest.query.get_or_404(demo_id)

    new_status = (request.form.get("status") or "").strip()
    if new_status not in {"new", "contacted", "scheduled", "closed"}:
        flash("Invalid status.", "error")
        return redirect(url_for("admin.demo_request_view", demo_id=demo_id))

    row.status = new_status
    db.session.commit()
    flash("Status updated.", "success")

    nxt = (request.form.get("next") or "").strip()
    if nxt:
        return redirect(nxt)

    return redirect(url_for("admin.demo_requests"))


# -----------------------------
# Demo Request (Delete)
# -----------------------------
@admin_bp.post("/admin/demo-requests/<int:demo_id>/delete")
@login_required
def demo_request_delete(demo_id: int):
    _require_admin()
    row = DemoRequest.query.get_or_404(demo_id)
    db.session.delete(row)
    db.session.commit()
    flash("Demo request deleted.", "success")

    nxt = (request.form.get("next") or "").strip()
    if nxt:
        return redirect(nxt)

    return redirect(url_for("admin.demo_requests"))


# -----------------------------
# CSV Export
# -----------------------------
@admin_bp.get("/admin/demo-requests.csv")
@login_required
def demo_requests_csv():
    _require_admin()

    qry, _filters = _build_demo_request_query()
    rows = qry.order_by(DemoRequest.created_at.desc()).all()

    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(["created_at", "name", "email", "church", "role", "status", "ip", "message"])
    for r in rows:
        w.writerow([r.created_at, r.name, r.email, r.church, r.role, r.status, r.ip, r.message])

    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=demo_requests.csv"},
    )