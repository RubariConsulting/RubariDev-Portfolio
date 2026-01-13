# backend/churchops/routes/access_settings.py

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
import io
import zipfile
import re

from flask import Blueprint, abort, current_app, g, redirect, request, send_file, url_for
from flask_login import current_user, login_required
from markupsafe import escape

from ..layout import wrap_page

# Permission helper (DB-first with JSON fallback in Step 2)
try:
    from churchops.access_control.permissions import has_permission, get_permissions  # type: ignore
except Exception:  # pragma: no cover
    def has_permission(*args: Any, **kwargs: Any) -> bool:  # type: ignore
        return False
    def get_permissions(*args: Any, **kwargs: Any) -> Dict[str, Any]:  # type: ignore
        return {}

# SQLAlchemy models (created in Step 1)
try:
    from churchops.models import (  # type: ignore
        db,
        Tenant,
        Role,
        Department,
        PermissionRule,
        PermissionModule,
        PermissionAction,
    )
except Exception:  # pragma: no cover
    db = None  # type: ignore
    Tenant = None  # type: ignore
    Role = None  # type: ignore
    Department = None  # type: ignore
    PermissionRule = None  # type: ignore
    PermissionModule = None  # type: ignore
    PermissionAction = None  # type: ignore


access_bp = Blueprint("access_settings", __name__)


# ---------------------------------------------------------------------------
# Step 3: DB-driven Access Control UI (with safe fallback)
# ---------------------------------------------------------------------------

_DEFAULT_ACTIONS: List[Dict[str, Any]] = [
    {"key": "view", "label": "View", "sort_order": 10},
    {"key": "edit", "label": "Edit", "sort_order": 20},
    {"key": "create", "label": "Create", "sort_order": 30},
    {"key": "delete", "label": "Delete", "sort_order": 40},
    {"key": "approve", "label": "Approve", "sort_order": 50},
    {"key": "assign", "label": "Assign", "sort_order": 60},
    {"key": "export", "label": "Export", "sort_order": 70},
    {"key": "manage", "label": "Manage", "sort_order": 80},
]

_DEFAULT_ROLE_TEMPLATES: List[Tuple[str, str]] = [
    ("owner", "Owner"),
    ("admin", "Admin"),
    ("pastor", "Pastor"),
    ("hod", "Head of Department"),
    ("minister", "Minister"),
    ("viewer", "Viewer"),
]

_DEFAULT_DEPT_TEMPLATES: List[Tuple[str, str]] = [
    ("finance", "Finance"),
    ("ushering", "Ushering"),
    ("protocol", "Protocol"),
    ("media", "Media"),
    ("children", "Children"),
    ("teenage", "Teenage"),
    ("welfare", "Welfare"),
    ("choir", "Choir"),
]


def _tenant_db_id() -> Optional[int]:
    """Resolve current tenant DB id (int)."""
    try:
        tid = getattr(g, "tenant_db_id", None)
        if tid is not None:
            return int(tid)
    except Exception:
        pass

    # Fallback: resolve by slug if possible
    try:
        slug = getattr(g, "tenant_slug", None) or getattr(g, "tenant_id", None)
        if slug and Tenant is not None:
            t = Tenant.query.filter_by(slug=str(slug)).first()
            if t:
                return int(t.id)
    except Exception:
        pass

    return None


def _humanize_key(k: str) -> str:
    k = (k or "").strip().replace("-", " ").replace("_", " ")
    k = re.sub(r"\s+", " ", k).strip()
    return k.title() if k else ""


def _ensure_catalogs_seeded() -> None:
    """Ensure PermissionAction and PermissionModule have rows.

    This is safe to run on every request (idempotent inserts).
    """
    if db is None or PermissionAction is None or PermissionModule is None:
        return

    # Seed actions
    try:
        if PermissionAction.query.count() == 0:
            for a in _DEFAULT_ACTIONS:
                db.session.add(
                    PermissionAction(
                        key=a["key"],
                        label=a["label"],
                        sort_order=int(a["sort_order"]),
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow(),
                    )
                )
            db.session.commit()
    except Exception:
        db.session.rollback()

    # Seed modules from existing JSON permissions + some known defaults
    try:
        existing = {m.key for m in PermissionModule.query.all()}
    except Exception:
        existing = set()

    keys: Set[str] = set()

    try:
        perms = get_permissions()
        # New shape: {"roles":{...}, "departments":{...}}
        roles_map = perms.get("roles") if isinstance(perms, dict) else None
        depts_map = perms.get("departments") if isinstance(perms, dict) else None
        if isinstance(roles_map, dict):
            for _, rconf in roles_map.items():
                if isinstance(rconf, dict):
                    keys.update([str(x) for x in rconf.keys()])
        if isinstance(depts_map, dict):
            for _, dconf in depts_map.items():
                if isinstance(dconf, dict):
                    keys.update([str(x) for x in dconf.keys()])

        # Legacy shape: top-level role keys
        if not isinstance(roles_map, dict):
            if isinstance(perms, dict):
                for _, conf in perms.items():
                    if isinstance(conf, dict):
                        keys.update([str(x) for x in conf.keys()])
    except Exception:
        pass

    # Always include access control itself
    keys.update({"access_control", "settings"})

    # Seed any missing module keys with best-effort labeling
    if keys:
        try:
            for k in sorted(keys):
                k = (k or "").strip()
                if not k or k in existing:
                    continue
                db.session.add(
                    PermissionModule(
                        key=k,
                        label=_humanize_key(k) or k,
                        group_name="General",
                        sort_order=100,
                        is_enabled=True,
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow(),
                    )
                )
            db.session.commit()
        except Exception:
            db.session.rollback()


def _ensure_tenant_roles_and_departments(tenant_id: int) -> None:
    """Ensure tenant has at least some roles/departments to start from."""
    if db is None or Role is None or Department is None:
        return

    try:
        if Role.query.filter_by(tenant_id=tenant_id).count() == 0:
            now = datetime.utcnow()
            for key, name in _DEFAULT_ROLE_TEMPLATES:
                db.session.add(
                    Role(
                        tenant_id=tenant_id,
                        key=key,
                        name=name,
                        is_system=True,
                        created_at=now,
                        updated_at=now,
                    )
                )
            db.session.commit()
    except Exception:
        db.session.rollback()

    try:
        if Department.query.filter_by(tenant_id=tenant_id).count() == 0:
            now = datetime.utcnow()
            for key, name in _DEFAULT_DEPT_TEMPLATES:
                db.session.add(
                    Department(
                        tenant_id=tenant_id,
                        key=key,
                        name=name,
                        is_system=True,
                        created_at=now,
                        updated_at=now,
                    )
                )
            db.session.commit()
    except Exception:
        db.session.rollback()


def _fetch_actions() -> List[Any]:
    if PermissionAction is None:
        return []
    try:
        return (
            PermissionAction.query.order_by(PermissionAction.sort_order.asc(), PermissionAction.key.asc()).all()
        )
    except Exception:
        return []


def _fetch_modules() -> List[Any]:
    if PermissionModule is None:
        return []
    try:
        return (
            PermissionModule.query.filter_by(is_enabled=True)
            .order_by(PermissionModule.group_name.asc(), PermissionModule.sort_order.asc(), PermissionModule.key.asc())
            .all()
        )
    except Exception:
        return []


def _fetch_roles(tenant_id: int) -> List[Any]:
    if Role is None:
        return []
    try:
        return Role.query.filter_by(tenant_id=tenant_id).order_by(Role.name.asc()).all()
    except Exception:
        return []


def _fetch_departments(tenant_id: int) -> List[Any]:
    if Department is None:
        return []
    try:
        return Department.query.filter_by(tenant_id=tenant_id).order_by(Department.name.asc()).all()
    except Exception:
        return []


def _allowed_set_for_scope(
    tenant_id: int, role_id: Optional[int], dept_id: Optional[int]
) -> Set[Tuple[str, str]]:
    """Return {(feature, action)} for allowed=True rules for this scope."""
    if PermissionRule is None:
        return set()
    try:
        q = PermissionRule.query.filter_by(tenant_id=tenant_id)
        if role_id is not None:
            q = q.filter_by(role_id=int(role_id), department_id=None)
        elif dept_id is not None:
            q = q.filter_by(department_id=int(dept_id), role_id=None)
        else:
            return set()

        out: Set[Tuple[str, str]] = set()
        for r in q.all():
            try:
                if bool(r.allowed):
                    out.add((str(r.feature), str(r.action)))
            except Exception:
                continue
        return out
    except Exception:
        return set()


def _save_rules_for_scope(
    tenant_id: int,
    role_id: Optional[int],
    dept_id: Optional[int],
    checked: Set[Tuple[str, str]],
    protect_access_control: bool,
) -> None:
    """Persist rules for selected scope.

    SAFE MIGRATION BEHAVIOR:
    - We only store allowed=True rows for checked boxes.
    - Unchecked boxes DO NOT create a deny row (so legacy JSON can still apply).
    """
    if db is None or PermissionRule is None:
        return

    try:
        # Remove previous allowed rules for this scope (we only store allow rows)
        q = PermissionRule.query.filter_by(tenant_id=tenant_id)
        if role_id is not None:
            q = q.filter_by(role_id=int(role_id), department_id=None)
        elif dept_id is not None:
            q = q.filter_by(department_id=int(dept_id), role_id=None)
        else:
            return

        q.delete(synchronize_session=False)
        db.session.flush()

        now = datetime.utcnow()

        # Guard: keep access control visible/editable for protected roles
        if protect_access_control:
            checked = set(checked)
            checked.add(("access_control", "view"))
            checked.add(("access_control", "edit"))

        for feature, action in sorted(checked):
            db.session.add(
                PermissionRule(
                    tenant_id=tenant_id,
                    role_id=int(role_id) if role_id is not None else None,
                    department_id=int(dept_id) if dept_id is not None else None,
                    feature=str(feature),
                    action=str(action),
                    allowed=True,
                    created_at=now,
                    updated_at=now,
                )
            )

        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def _group_modules(modules: List[Any]) -> Dict[str, List[Any]]:
    out: Dict[str, List[Any]] = {}
    for m in modules:
        gname = getattr(m, "group_name", None) or "General"
        out.setdefault(str(gname), []).append(m)
    return out


def _can_manage_access_control() -> bool:
    # Always allow platform super admin
    try:
        if getattr(current_user, "is_super_admin", False):
            return True
    except Exception:
        pass

    # Allow legacy admin
    try:
        if (getattr(current_user, "role", "") or "").strip().lower() == "admin":
            return True
    except Exception:
        pass

    # Otherwise rely on permission system (DB-first with JSON fallback)
    try:
        return bool(has_permission(current_user, "access_control", "edit") or has_permission(current_user, "settings", "edit"))
    except Exception:
        return False


@access_bp.route("/settings/access-control", methods=["GET", "POST"])
@login_required
def access_control_settings():
    """Redesigned Access Control page (Step 3)."""
    if not _can_manage_access_control():
        abort(403)

    tenant_id = _tenant_db_id()
    if tenant_id is None:
        abort(400)

    # Ensure registries exist (modules/actions/roles/departments)
    _ensure_catalogs_seeded()
    _ensure_tenant_roles_and_departments(int(tenant_id))

    scope = (request.args.get("scope") or request.form.get("scope") or "role").strip().lower()
    if scope not in {"role", "dept"}:
        scope = "role"

    # Load options
    actions = _fetch_actions()
    modules = _fetch_modules()
    grouped = _group_modules(modules)

    roles = _fetch_roles(int(tenant_id))
    depts = _fetch_departments(int(tenant_id))

    # Selected role/dept
    selected_role_id: Optional[int] = None
    selected_dept_id: Optional[int] = None

    if scope == "role":
        raw = request.args.get("role") or request.form.get("role") or ""
        if raw and raw.isdigit():
            selected_role_id = int(raw)
        elif roles:
            selected_role_id = int(getattr(roles[0], "id"))
    else:
        raw = request.args.get("dept") or request.form.get("dept") or ""
        if raw and raw.isdigit():
            selected_dept_id = int(raw)
        elif depts:
            selected_dept_id = int(getattr(depts[0], "id"))

    # Existing allow rules
    allowed = _allowed_set_for_scope(int(tenant_id), selected_role_id, selected_dept_id)

    # Determine whether to protect access control for this save
    protect_access_control = False
    selected_role_key = ""
    if scope == "role" and selected_role_id is not None and Role is not None:
        try:
            r = Role.query.get(int(selected_role_id))
            if r:
                selected_role_key = str(r.key or "").strip().lower()
        except Exception:
            selected_role_key = ""

    if scope == "role" and selected_role_key in {"owner", "admin"}:
        protect_access_control = True

    # POST: Save rules
    if request.method == "POST":
        # Collect checked boxes
        checked: Set[Tuple[str, str]] = set()
        for m in modules:
            mkey = str(getattr(m, "key"))
            for a in actions:
                akey = str(getattr(a, "key"))
                field = f"perm__{mkey}__{akey}"
                if request.form.get(field) == "on":
                    checked.add((mkey, akey))

        try:
            _save_rules_for_scope(
                int(tenant_id),
                selected_role_id if scope == "role" else None,
                selected_dept_id if scope == "dept" else None,
                checked,
                protect_access_control=protect_access_control,
            )
        except Exception:
            # Show a simple error (wrap_page handles messages area)
            body_html = "<div class='co-card'><b>Save failed.</b> Check server logs for details.</div>"
            return wrap_page("Access Control", "settings", body_html)

        # Redirect back to GET to avoid resubmit
        if scope == "role":
            return redirect(url_for("access_settings.access_control_settings", scope="role", role=str(selected_role_id or "")))
        return redirect(url_for("access_settings.access_control_settings", scope="dept", dept=str(selected_dept_id or "")))

    # Build UI controls
    def _option_list(items: List[Any], selected_id: Optional[int]) -> str:
        out = []
        for it in items:
            iid = int(getattr(it, "id"))
            name = str(getattr(it, "name", getattr(it, "key", "")) or "")
            sel = " selected" if selected_id == iid else ""
            out.append(f"<option value='{iid}'{sel}>{escape(name)}</option>")
        return "\n".join(out)

    role_select_html = f"""<select name="role" id="roleSel" class="co-select" onchange="onRoleChange(this.value)">
    {_option_list(roles, selected_role_id)}
    </select>""" if roles else "<span class='co-muted'>No roles</span>"

    dept_select_html = f"""<select name="dept" id="deptSel" class="co-select" onchange="onDeptChange(this.value)">
    {_option_list(depts, selected_dept_id)}
    </select>""" if depts else "<span class='co-muted'>No departments</span>"

    # Render module rows
    action_headers = "".join(
        f"<th class='co-th-action'>{escape(str(getattr(a,'label',getattr(a,'key',''))))}</th>"
        for a in actions
    )

    groups_html_parts: List[str] = []
    for group_name, mods in grouped.items():
        # Per-group bulk toggles (one per action)
        bulk_toggles = "".join(
            f"""<label class="co-bulk">
                <input type="checkbox" data-bulk-group="{escape(group_name)}" data-bulk-action="{escape(str(getattr(a,'key')))}" onchange="bulkToggleGroup(this)">
                <span>{escape(str(getattr(a,'label',getattr(a,'key',''))))}</span>
            </label>"""
            for a in actions
        )

        rows = []
        for m in mods:
            mkey = str(getattr(m, "key"))
            mlabel = str(getattr(m, "label", mkey))
            cells = []
            for a in actions:
                akey = str(getattr(a, "key"))
                field = f"perm__{mkey}__{akey}"
                checked = " checked" if (mkey, akey) in allowed else ""
                cells.append(
                    f"""<td class="co-td-action">
                        <input type="checkbox" name="{escape(field)}" id="{escape(field)}"
                               data-module="{escape(mkey)}" data-action="{escape(akey)}"
                               data-group="{escape(group_name)}" data-label="{escape(mlabel.lower())}"{checked}>
                    </td>"""
                )

            rows.append(
                f"""<tr class="co-row" data-group="{escape(group_name)}" data-label="{escape(mlabel.lower())}">
                    <td class="co-td-module">
                      <div class="co-module">
                        <div class="co-module-name">{escape(mlabel)}</div>
                        <div class="co-module-key">{escape(mkey)}</div>
                      </div>
                    </td>
                    {''.join(cells)}
                </tr>"""
            )

        groups_html_parts.append(
            f"""<section class="co-group" data-group="{escape(group_name)}">
                <div class="co-group-head">
                  <div class="co-group-title">{escape(group_name)}</div>
                  <div class="co-group-bulk">
                    <span class="co-muted">Toggle group:</span>
                    {bulk_toggles}
                  </div>
                </div>

                <div class="co-table-wrap">
                  <table class="co-table">
                    <thead>
                      <tr>
                        <th class="co-th-module">Module</th>
                        {action_headers}
                      </tr>
                    </thead>
                    <tbody>
                      {''.join(rows)}
                    </tbody>
                  </table>
                </div>
            </section>"""
        )

    groups_html = "".join(groups_html_parts) if groups_html_parts else "<div class='co-muted'>No modules found.</div>"

    scope_tabs = f"""<div class="co-tabs">
      <a class="co-tab {'active' if scope=='role' else ''}" href="{escape(url_for('access_settings.access_control_settings', scope='role', role=str(selected_role_id or '')))}">Roles</a>
      <a class="co-tab {'active' if scope=='dept' else ''}" href="{escape(url_for('access_settings.access_control_settings', scope='dept', dept=str(selected_dept_id or '')))}">Departments</a>
    </div>"""

    subject_picker = f"""<div class="co-subject">
      <div class="co-subject-left">
        <div class="co-subject-label">{'Role' if scope=='role' else 'Department'}</div>
        <div class="co-subject-control">{role_select_html if scope=='role' else dept_select_html}</div>
      </div>

      <div class="co-subject-right">
        <div class="co-search">
          <input id="permSearch" class="co-input" type="search" placeholder="Search modules…" oninput="filterModules(this.value)">
        </div>
        <div class="co-quick">
          <button type="button" class="co-btn" onclick="setAll(true)">Grant all</button>
          <button type="button" class="co-btn" onclick="setActionAll('view', true)">View all</button>
          <button type="button" class="co-btn" onclick="clearAll()">Clear</button>
        </div>
      </div>
    </div>"""

    note_html = """<div class="co-note">
      <b>Migration-safe mode:</b> only the checked permissions are stored in SQLite right now.
      Unchecked items will fall back to legacy permissions until we switch to strict DB mode.
    </div>"""

    body_html = f"""
    <style>
      .co-wrap {{ max-width: 1200px; margin: 0 auto; }}
      .co-card {{ background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.10); border-radius: 14px; padding: 16px; }}
      .co-header {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; }}
      .co-title {{ font-size: 18px; font-weight: 800; letter-spacing: 0.2px; }}
      .co-muted {{ opacity: 0.75; font-size: 13px; }}
      .co-tabs {{ display: inline-flex; gap: 8px; }}
      .co-tab {{ padding: 8px 12px; border-radius: 999px; border: 1px solid rgba(255,255,255,0.14); text-decoration: none; color: inherit; font-weight: 700; font-size: 13px; opacity: 0.9; }}
      .co-tab.active {{ background: rgba(79,70,229,0.25); border-color: rgba(79,70,229,0.45); }}
      .co-subject {{ display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; }}
      .co-subject-left {{ display: flex; align-items: center; gap: 10px; }}
      .co-subject-label {{ font-weight: 800; font-size: 13px; opacity: 0.95; }}
      .co-select, .co-input {{ padding: 9px 10px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.14); background: rgba(0,0,0,0.20); color: inherit; }}
      .co-search {{ min-width: 240px; }}
      .co-quick {{ display: inline-flex; gap: 8px; flex-wrap: wrap; }}
      .co-btn {{ padding: 8px 11px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.14); background: rgba(255,255,255,0.04); color: inherit; cursor: pointer; font-weight: 700; font-size: 13px; }}
      .co-btn.primary {{ background: rgba(34,197,94,0.20); border-color: rgba(34,197,94,0.45); }}
      .co-note {{ margin-top: 10px; padding: 10px 12px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.10); background: rgba(255,255,255,0.03); font-size: 13px; }}
      .co-group {{ margin-top: 14px; }}
      .co-group-head {{ display:flex; align-items:center; justify-content: space-between; gap: 12px; padding: 10px 0 8px; }}
      .co-group-title {{ font-weight: 900; letter-spacing: 0.2px; }}
      .co-group-bulk {{ display:flex; gap: 8px; align-items:center; flex-wrap: wrap; }}
      .co-bulk {{ display:flex; align-items:center; gap: 6px; font-size: 12px; border: 1px solid rgba(255,255,255,0.12); padding: 6px 10px; border-radius: 999px; background: rgba(255,255,255,0.03); }}
      .co-table-wrap {{ overflow-x: auto; border-radius: 14px; border: 1px solid rgba(255,255,255,0.10); }}
      .co-table {{ width: 100%; border-collapse: collapse; min-width: 760px; }}
      .co-table th, .co-table td {{ padding: 10px 12px; border-bottom: 1px solid rgba(255,255,255,0.08); }}
      .co-th-module {{ text-align:left; }}
      .co-th-action {{ text-align:center; width: 110px; }}
      .co-td-action {{ text-align:center; }}
      .co-module-name {{ font-weight: 800; }}
      .co-module-key {{ font-size: 12px; opacity: 0.70; }}
      .co-actions {{ display:flex; align-items:center; justify-content:flex-end; gap: 10px; margin-top: 14px; }}
      input[type="checkbox"] {{ width: 16px; height: 16px; cursor: pointer; }}
      @media (max-width: 720px) {{
        .co-search {{ min-width: 180px; }}
      }}
    </style>

    <div class="co-wrap">
      <div class="co-header">
        <div>
          <div class="co-title">Access Control</div>
          <div class="co-muted">Configure permissions per role/department (tenant-scoped). Tenant: {escape(str(getattr(g,'tenant_slug', getattr(g,'tenant_id',''))))}</div>
        </div>
        {scope_tabs}
      </div>

      <form method="POST" class="co-card">
        <input type="hidden" name="scope" value="{escape(scope)}">
        {subject_picker}
        {note_html}

        {groups_html}

        <div class="co-actions">
          <button type="submit" class="co-btn primary">Save changes</button>
          <a class="co-btn" href="/app">Back</a>
        </div>
      </form>
    </div>

    <script>
      function onRoleChange(roleId) {{
        const url = new URL(window.location.href);
        url.searchParams.set('scope','role');
        url.searchParams.set('role', roleId);
        window.location.href = url.toString();
      }}
      function onDeptChange(deptId) {{
        const url = new URL(window.location.href);
        url.searchParams.set('scope','dept');
        url.searchParams.set('dept', deptId);
        window.location.href = url.toString();
      }}

      function filterModules(q) {{
        q = (q || '').toLowerCase().trim();
        const rows = document.querySelectorAll('.co-row');
        rows.forEach(r => {{
          const label = (r.getAttribute('data-label') || '');
          const show = (!q) || label.includes(q);
          r.style.display = show ? '' : 'none';
        }});
        // hide empty groups
        document.querySelectorAll('.co-group').forEach(g => {{
          const anyVisible = Array.from(g.querySelectorAll('tbody tr')).some(tr => tr.style.display !== 'none');
          g.style.display = anyVisible ? '' : 'none';
        }});
      }}

      function setAll(value) {{
        document.querySelectorAll('input[type="checkbox"][data-module]').forEach(cb => cb.checked = !!value);
      }}

      function clearAll() {{
        setAll(false);
      }}

      function setActionAll(actionKey, value) {{
        document.querySelectorAll('input[type="checkbox"][data-action="'+actionKey+'"]').forEach(cb => cb.checked = !!value);
      }}

      function bulkToggleGroup(el) {{
        const grp = el.getAttribute('data-bulk-group');
        const action = el.getAttribute('data-bulk-action');
        const val = !!el.checked;
        document.querySelectorAll('input[type="checkbox"][data-group="'+grp+'"][data-action="'+action+'"]').forEach(cb => cb.checked = val);
      }}
    </script>
    """

    return wrap_page("Access Control", "settings", body_html)


# ---------- DATA BACKUP (JSON -> ZIP) ----------

_BACKUP_BASE_DIR = Path(__file__).resolve().parents[1]

_JSON_DATA_FILES = [
    _BACKUP_BASE_DIR / "attendance_data.json",
    _BACKUP_BASE_DIR / "hf_attendance_data.json",
    _BACKUP_BASE_DIR / "house_fellowships_data.json",
    _BACKUP_BASE_DIR / "collections_data.json",
    _BACKUP_BASE_DIR / "expenses_data.json",
    _BACKUP_BASE_DIR / "volunteers_data.json",
    _BACKUP_BASE_DIR / "users.json",
    _BACKUP_BASE_DIR / "access_control.json",
    _BACKUP_BASE_DIR / "permissions.json",
]


@access_bp.route("/settings/backup")
@login_required
def settings_backup_page():
    # Simple settings page entry (keep behaviour)
    if not _can_manage_access_control():
        abort(403)

    files_list = "".join(
        f"<li><code>{escape(p.name)}</code> {'✅' if p.exists() else '—'}</li>" for p in _JSON_DATA_FILES
    )

    body_html = f"""
    <div class="co-card">
      <h2 style="margin-top:0;">Backup</h2>
      <p class="co-muted">Download a ZIP containing the legacy JSON data files.</p>
      <ul>{files_list}</ul>
      <div style="display:flex; gap:10px; flex-wrap:wrap; margin-top: 12px;">
        <a class="co-btn primary" href="/settings/backup/download">Download ZIP</a>
        <a class="co-btn" href="/settings/access-control">Back to Access Control</a>
      </div>
    </div>
    """
    return wrap_page("Backup", "settings", body_html)


@access_bp.route("/settings/backup/download")
@login_required
def settings_backup_download():
    if not _can_manage_access_control():
        abort(403)

    mem = io.BytesIO()
    with zipfile.ZipFile(mem, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in _JSON_DATA_FILES:
            if path.exists():
                zf.write(path, arcname=path.name)

    mem.seek(0)
    filename = f"churchops_backup_{date.today().isoformat()}.zip"

    return send_file(
        mem,
        mimetype="application/zip",
        as_attachment=True,
        download_name=filename,
    )
