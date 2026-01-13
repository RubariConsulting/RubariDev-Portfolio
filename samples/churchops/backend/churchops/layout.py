# backend/churchops/layout.py

from __future__ import annotations

from typing import Optional
from urllib.parse import quote, urlsplit, urlunsplit, parse_qsl, urlencode

from flask import session, url_for, get_flashed_messages, request
from flask_login import current_user
from flask_wtf.csrf import generate_csrf

from churchops.access_control.permissions import has_permission
from markupsafe import escape

NavKey = str


# -----------------------------
# i18n (EN/FR) — lightweight, local to layout
# -----------------------------
_I18N = {
    "en": {
        "nav.dashboard": "Dashboard",
        "nav.collections": "Collections",
        "nav.expenses": "Expenses",
        "nav.documentation": "Documentation",
        "nav.attendance": "Attendance",
        "nav.church_attendance": "Church attendance",
        "nav.house_fellowship": "House fellowship",
        "nav.programs": "Programs",
        "nav.action_items": "Action items",
        "nav.tasks": "Tasks",
        "nav.directory": "Directory",
        "nav.birthdays": "Birthdays",
        "nav.anniversaries": "Anniversaries",
        "nav.followups": "Follow-ups",
        "nav.volunteers": "Volunteers",
        "nav.transport": "Transport",
        "nav.resources": "Resources",
        "nav.admin_dashboard": "Admin dashboard",
        "nav.access_control": "Access control",
        "nav.backup": "Backup",
        "nav.logout": "Logout",
        "nav.sign_in": "Sign in",
        "nav.super_admin": "Super Admin",
        "nav.tenants": "Tenants",
        "nav.users": "Users",
        "nav.tenant": "Tenant",
        "nav.clear": "Clear",
        "nav.menu": "Menu",
        "nav.close": "Close",
        "theme.dark": "Dark",
        "theme.light": "Light",
        "aria.switch_language": "Switch language",
        "aria.toggle_menu": "Toggle menu",
        "aria.brand_dashboard": "ChurchOps dashboard",
        "footer.tagline": "Church management made simple",
        "footer.built_by": "Built by",
    },
    "fr": {
        "nav.dashboard": "Tableau de bord",
        "nav.collections": "Collectes",
        "nav.expenses": "Dépenses",
        "nav.documentation": "Documentation",
        "nav.attendance": "Présence",
        "nav.church_attendance": "Présence à l’église",
        "nav.house_fellowship": "Groupe de maison",
        "nav.programs": "Programmes",
        "nav.action_items": "Actions",
        "nav.tasks": "Tâches",
        "nav.directory": "Annuaire",
        "nav.birthdays": "Anniversaires",
        "nav.anniversaries": "Anniversaires de mariage",
        "nav.followups": "Suivis",
        "nav.volunteers": "Bénévoles",
        "nav.transport": "Transport",
        "nav.resources": "Ressources",
        "nav.admin_dashboard": "Tableau admin",
        "nav.access_control": "Contrôle d'accès",
        "nav.backup": "Sauvegarde",
        "nav.logout": "Déconnexion",
        "nav.sign_in": "Connexion",
        "nav.super_admin": "Super Administrateur",
        "nav.tenants": "Organisations",
        "nav.users": "Utilisateurs",
        "nav.tenant": "Organisation",
        "nav.clear": "Effacer",
        "nav.menu": "Menu",
        "nav.close": "Fermer",
        "theme.dark": "Sombre",
        "theme.light": "Clair",
        "aria.switch_language": "Changer de langue",
        "aria.toggle_menu": "Basculer le menu",
        "aria.brand_dashboard": "Tableau de bord ChurchOps",
        "footer.tagline": "Gestion d'église simplifiée",
        "footer.built_by": "Construit par",
    },
}


def _get_lang() -> str:
    try:
        v = (session.get("lang") or "en").strip().lower()
        return v if v in ("en", "fr") else "en"
    except Exception:
        return "en"


def _t(key: str, default: Optional[str] = None) -> str:
    lang = _get_lang()
    v = _I18N.get(lang, {}).get(key)
    if v:
        return v
    v = _I18N.get("en", {}).get(key)
    if v:
        return v
    return default if default is not None else key


def _nav_link(label: str, key: NavKey, href: str, active: Optional[NavKey]) -> str:
    cls = "nav-link"
    if active == key:
        cls += " nav-link-active"
    return f'<a href="{href}" class="{cls}" data-nav-key="{key}"><span class="nav-label">{label}</span></a>'


def _nav_divider() -> str:
    return '<div class="nav-divider" aria-hidden="true"></div>'


def _lang_toggle_html() -> str:
    lang = _get_lang()
    next_url = "/"
    try:
        # preserve current page after switching language
        next_url = request.full_path or request.path or "/"
        # normalize weird trailing ? from full_path
        if next_url.endswith("?"):
            next_url = next_url[:-1]
        if not next_url:
            next_url = "/"
    except Exception:
        next_url = "/"

    target = "fr" if lang == "en" else "en"
    label = "FR" if target == "fr" else "EN"
    href = f"/lang/{target}?next={quote(next_url, safe='')}"
    aria = _t("aria.switch_language")
    return f"""
<a
  id="langToggle"
  class="lang-toggle-btn"
  href="{href}"
  aria-label="{aria}"
  title="{aria}"
>
  🌐 {label}
</a>
""".strip()


def _sanitize_tenant_id(v: str) -> str:
    v = (v or "").strip().lower()
    # keep it simple; your core sanitizer lives elsewhere
    return "".join(ch for ch in v if (ch.isalnum() or ch in "-_")).strip("-_") or ""


def _current_tenant_from_request() -> str:
    """
    Option 1 implementation:
    - Tenant context is carried via ?tenant=<id> (super-admin view switch)
    - We DO NOT persist it server-side here (no session switching, no writes)
    """
    try:
        tid = request.args.get("tenant", "") or ""
        tid = _sanitize_tenant_id(tid)
        return tid
    except Exception:
        return ""


def _append_tenant_param(href: str, tenant_id: str) -> str:
    """
    Append/replace tenant=<id> on internal links.
    - Avoid duplicating tenant param
    - Preserve existing query params
    """
    if not tenant_id:
        return href

    try:
        parts = urlsplit(href)
        # Only decorate internal links (relative paths) and same-host paths
        # If href is absolute to another host, do nothing.
        if parts.scheme and parts.netloc:
            return href

        q = parse_qsl(parts.query, keep_blank_values=True)
        q = [(k, v) for (k, v) in q if k != "tenant"]
        q.append(("tenant", tenant_id))
        new_query = urlencode(q)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))
    except Exception:
        sep = "&" if "?" in href else "?"
        if "tenant=" in href:
            return href
        return f"{href}{sep}tenant={quote(tenant_id)}"


def build_nav(active: Optional[NavKey] = None) -> str:
    """
    Nav keys / permissions:
      - Programs:        "programs" (legacy: "epics")
      - Action Items:    "action_items" (legacy: "stories")
      - Tasks:           "tasks"
      - Documentation:   "docs" (standalone module)
    """

    # Normalize active key so legacy pages still highlight correctly
    active_norm = active
    if active_norm == "epics":
        active_norm = "programs"
    elif active_norm == "stories":
        active_norm = "action_items"

    brand_html = f"""
    <div class="brand">
      <a href="/dashboard" class="brand-link" aria-label="{_t('aria.brand_dashboard')}">
        <img src="/static/brand/logo.svg" alt="ChurchOps" class="brand-logo" />
      </a>
    </div>
    """

    links: list[str] = []

    if current_user.is_authenticated:
        role = getattr(current_user, "role", "") or ""
        dept = getattr(current_user, "department", "") or ""

        # -----------------------------
        # Super Admin detection (safe + minimal)
        # -----------------------------
        is_super_admin = False
        try:
            is_super_admin = (
                (role == "super_admin")
                or bool(getattr(current_user, "is_super_admin", False))
                or bool(getattr(current_user, "is_superuser", False))
                or bool(getattr(current_user, "is_super", False))
            )
        except Exception:
            is_super_admin = (role == "super_admin")

        # Option 1: super-admin "views" a tenant using query param, carried through nav links
        active_tenant = _current_tenant_from_request() if is_super_admin else ""

        def H(href: str) -> str:
            # Decorate links for super-admin ONLY, so tenant context persists while browsing
            return _append_tenant_param(href, active_tenant) if is_super_admin and active_tenant else href

        # For NAV visibility only: treat super_admin as admin for permission checks
        role_for_perm = (role or "").strip().lower()

        core_modules = [
            ("overview", _t("nav.dashboard"), "/dashboard"),
            ("collections", _t("nav.collections"), "/collections/summary"),
            ("expenses", _t("nav.expenses"), "/expenses/summary"),
        ]

        people_modules = [
            ("followups", _t("nav.followups"), "/followups"),
            ("volunteers", _t("nav.volunteers"), "/volunteers/summary"),
            ("transport", _t("nav.transport"), "/transport/summary"),
            ("resources", _t("nav.resources"), "/resources/summary"),
        ]

        try:
            if active_norm:
                known_keys = {
                    "overview",
                    "collections",
                    "expenses",
                    "programs",
                    "action_items",
                    "tasks",
                    "attendance",
                    "hf_attendance",
                    "directory",
                    "anniversaries",
                    "followups",
                    "volunteers",
                    "transport",
                    "docs",
                    "settings",
                    "backup",
                    "admin",
                    "epics",
                    "stories",
                    # super admin keys
                    "super_admin",
                    "tenants",
                    "users",
                }
                if active in known_keys or active_norm in known_keys:
                    recent = session.get("recent_modules", [])
                    if not isinstance(recent, list):
                        recent = []
                    if active_norm in recent:
                        recent.remove(active_norm)
                    recent.insert(0, active_norm)
                    session["recent_modules"] = recent[:4]
        except Exception:
            pass

        # Optional: show tenant badge for super-admin when tenant is selected
        if is_super_admin and active_tenant:
            links.append(
                f"""
<div class="nav-tenant-badge" title="Super Admin tenant view">
  <span class="nav-tenant-pill">{_t('nav.tenant')}: <b>{escape(active_tenant)}</b></span>
  <a class="nav-tenant-clear" href="{H(_append_tenant_param('/dashboard', ''))}">{_t('nav.clear')}</a>
</div>
""".strip()
            )

        for key, label, href in core_modules:
            if has_permission(role_for_perm, dept, key, "view"):
                links.append(_nav_link(label, key, H(href), active_norm))

        # -----------------------------
        # Documentation (standalone module)
        # Visible to all authenticated users by default.
        # -----------------------------
        can_view_docs = True
        try:
            docs_view = has_permission(role_for_perm, dept, "docs", "view")
            documentation_view = has_permission(role_for_perm, dept, "documentation", "view")
            if docs_view or documentation_view:
                can_view_docs = True
            else:
                can_view_docs = True
        except Exception:
            can_view_docs = True

        if can_view_docs:
            links.append(_nav_link(_t("nav.documentation"), "docs", H("/docs"), active_norm))

        can_view_attendance = has_permission(role_for_perm, dept, "attendance", "view")
        can_view_hf = has_permission(role_for_perm, dept, "fellowships", "view")

        show_attendance_group = can_view_attendance or can_view_hf
        if show_attendance_group:
            attendance_group_active = active_norm in {"attendance", "hf_attendance"}
            attendance_group_active_attr = "true" if attendance_group_active else "false"

            attendance_children: list[str] = []
            if can_view_attendance:
                attendance_children.append(
                    _nav_link(_t("nav.church_attendance"), "attendance", H("/attendance/summary"), active_norm)
                )
            if can_view_hf:
                attendance_children.append(
                    _nav_link(_t("nav.house_fellowship"), "hf_attendance", H("/fellowships/attendance"), active_norm)
                )

            attendance_children_html = "\n".join(attendance_children)

            links.append(
                f"""
<div class="nav-group" data-group="attendance">
  <button
    type="button"
    class="nav-group-toggle {'nav-link-active' if attendance_group_active else ''}"
    id="attendanceGroupToggle"
    aria-expanded="{attendance_group_active_attr}"
  >
    <span class="nav-label">{_t('nav.attendance')}</span>
    <span class="nav-group-caret" aria-hidden="true">▸</span>
  </button>

  <div class="nav-group-children" id="attendanceGroupChildren">
    {attendance_children_html}
  </div>
</div>
""".strip()
            )

        can_view_programs = has_permission(role_for_perm, dept, "programs", "view") or has_permission(
            role_for_perm, dept, "epics", "view"
        )
        can_view_action_items = has_permission(role_for_perm, dept, "action_items", "view") or has_permission(
            role_for_perm, dept, "stories", "view"
        )
        can_view_tasks = has_permission(role_for_perm, dept, "tasks", "view")

        show_program_group = can_view_programs or can_view_action_items or can_view_tasks
        if show_program_group:
            group_active = active_norm in {"programs", "action_items", "tasks"}
            group_active_attr = "true" if group_active else "false"

            child_links: list[str] = []
            if can_view_programs:
                child_links.append(_nav_link(_t("nav.programs"), "programs", H("/programs"), active_norm))
            if can_view_action_items:
                child_links.append(
                    _nav_link(_t("nav.action_items"), "action_items", H("/action-items"), active_norm)
                )
            if can_view_tasks:
                child_links.append(_nav_link(_t("nav.tasks"), "tasks", H("/tasks"), active_norm))

            children_html = "\n".join(child_links)

            links.append(
                f"""
<div class="nav-group" data-group="programs">
  <button
    type="button"
    class="nav-group-toggle {'nav-link-active' if group_active else ''}"
    id="programsGroupToggle"
    aria-expanded="{group_active_attr}"
  >
    <span class="nav-label">{_t('nav.programs')}</span>
    <span class="nav-group-caret" aria-hidden="true">▸</span>
  </button>

  <div class="nav-group-children" id="programsGroupChildren">
    {children_html}
  </div>
</div>
""".strip()
            )

        can_view_birthdays = has_permission(role_for_perm, dept, "directory", "view")
        can_view_anniversaries = has_permission(role_for_perm, dept, "anniversaries", "view")

        show_directory_group = can_view_birthdays or can_view_anniversaries
        if show_directory_group:
            directory_group_active = active_norm in {"directory", "anniversaries"}
            directory_group_active_attr = "true" if directory_group_active else "false"

            directory_children: list[str] = []
            if can_view_birthdays:
                directory_children.append(_nav_link(_t("nav.birthdays"), "directory", H("/directory/summary"), active_norm))
            if can_view_anniversaries:
                directory_children.append(
                    _nav_link(_t("nav.anniversaries"), "anniversaries", H("/anniversaries/summary"), active_norm)
                )

            directory_children_html = "\n".join(directory_children)

            links.append(
                f"""
<div class="nav-group" data-group="directory">
  <button
    type="button"
    class="nav-group-toggle {'nav-link-active' if directory_group_active else ''}"
    id="directoryGroupToggle"
    aria-expanded="{directory_group_active_attr}"
  >
    <span class="nav-label">{_t('nav.directory')}</span>
    <span class="nav-group-caret" aria-hidden="true">▸</span>
  </button>

  <div class="nav-group-children" id="directoryGroupChildren">
    {directory_children_html}
  </div>
</div>
""".strip()
            )

        for key, label, href in people_modules:
            if has_permission(role_for_perm, dept, key, "view"):
                links.append(_nav_link(label, key, H(href), active_norm))

        admin_tools: list[str] = []

        # -----------------------------
        # Super Admin nav (links only)
        # -----------------------------
        if is_super_admin:
            admin_tools.append(_nav_link(_t("nav.super_admin"), "super_admin", H("/admin"), active_norm))
            admin_tools.append(_nav_link(_t("nav.tenants"), "tenants", H("/admin/tenants"), active_norm))
            admin_tools.append(_nav_link(_t("nav.users"), "users", H("/admin/users"), active_norm))

        if has_permission(role_for_perm, dept, "admin", "view"):
            admin_tools.append(
                _nav_link(_t("nav.admin_dashboard"), "admin", H(url_for("admin.admin_dashboard")), active_norm)
            )

        if has_permission(role_for_perm, dept, "settings", "view"):
            admin_tools.append(
                _nav_link(_t("nav.access_control"), "settings", H("/settings/access-control"), active_norm)
            )

        if getattr(current_user, "is_admin", False) or is_super_admin:
            admin_tools.append(_nav_link(_t("nav.backup"), "backup", H("/backup"), active_norm))

        if admin_tools:
            links.append(_nav_divider())
            links.extend(admin_tools)

    nav_links_html = """
    <div class="nav-links">
        {links}
    </div>
    """.format(links="\n        ".join(links))

    if current_user.is_authenticated:
        username = getattr(current_user, "username", "admin")
        right_html = f"""
        <div class="nav-user">
            <span class="nav-user-name"><span class="nav-label">{escape(username)}</span></span>
            <a href="/logout" class="nav-link-ghost"><span class="nav-label">{_t('nav.logout')}</span></a>
        </div>
        """
    else:
        right_html = f"""
        <div class="nav-user">
            <a href="/login" class="nav-link-ghost"><span class="nav-label">{_t('nav.sign_in')}</span></a>
        </div>
        """

    theme_toggle_html = f"""
<button id="themeToggle" class="theme-toggle-btn" type="button">🌙 {_t('theme.dark')}</button>
""".strip()

    lang_toggle_html = _lang_toggle_html()

    nav_fab_html = f"""
<button id="navFab" class="nav-fab" type="button" aria-label="{_t('aria.toggle_menu')}" aria-expanded="false">
  ☰ <span class="nav-fab-text">{_t('nav.menu')}</span>
</button>
""".strip()

    # Labels for JS (avoid hardcoded English strings in the UI)
    js_label_menu = _t("nav.menu")
    js_label_close = _t("nav.close")
    js_label_dark = _t("theme.dark")
    js_label_light = _t("theme.light")

    html = f"""
<!-- Sidebar -->
<div id="appSidebar" class="top-nav">
    {brand_html}
    {nav_links_html}
    {right_html}
</div>

{theme_toggle_html}
{lang_toggle_html}
{nav_fab_html}

<style>
  #appSidebar .brand {{
    width: 100%;
    display: flex;
    justify-content: center;
    padding: 12px 8px 8px;
    overflow: hidden;
  }}

  #appSidebar .brand-link {{
    display: flex;
    justify-content: center;
    align-items: center;
    width: 100%;
    text-decoration: none;
  }}

  #appSidebar .brand-logo {{
    display: block;
    width: 100%;
    max-width: 170px;
    height: auto;
    max-height: 64px;
    object-fit: contain;
  }}

  body.nav-collapsed #appSidebar .brand {{
    padding: 12px 0 8px;
  }}
  body.nav-collapsed #appSidebar .brand-logo {{
    max-width: 44px;
    max-height: 44px;
  }}

  .nav-divider {{
    height: 1px;
    width: 100%;
    margin: 10px 0;
    background: rgba(148, 163, 184, 0.35);
  }}

  .nav-tenant-badge {{
    width: 100%;
    padding: 6px 0 10px;
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .nav-tenant-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 10px;
    border-radius: 999px;
    font-size: 12px;
    border: 1px solid rgba(148, 163, 184, 0.45);
    background: rgba(255,255,255,0.85);
    color: #111827;
  }}
  body.dark-mode .nav-tenant-pill {{
    background: rgba(2, 6, 23, 0.55);
    border-color: rgba(51, 65, 85, 0.9);
    color: #e5e7eb;
  }}
  .nav-tenant-clear {{
    font-size: 12px;
    text-decoration: none;
    opacity: 0.8;
  }}
  .nav-tenant-clear:hover {{
    opacity: 1;
    text-decoration: underline;
  }}

  .theme-toggle-btn {{
      position: fixed;
      top: 18px;
      right: 24px;
      z-index: 100;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      border: 1px solid rgba(148, 163, 184, 0.6);
      background: #ffffff;
      color: #111827;
      cursor: pointer;
  }}
  .theme-toggle-btn:hover {{
      box-shadow: 0 6px 18px rgba(15, 23, 42, 0.18);
  }}
  body.dark-mode .theme-toggle-btn {{
      background: #020617;
      color: #e5e7eb;
      border-color: rgba(55, 65, 81, 0.9);
  }}

  .lang-toggle-btn {{
      position: fixed;
      top: 18px;
      right: 118px;
      z-index: 100;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      border: 1px solid rgba(148, 163, 184, 0.6);
      background: #ffffff;
      color: #111827;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-weight: 800;
  }}
  .lang-toggle-btn:hover {{
      box-shadow: 0 6px 18px rgba(15, 23, 42, 0.18);
  }}
  body.dark-mode .lang-toggle-btn {{
      background: #020617;
      color: #e5e7eb;
      border-color: rgba(55, 65, 81, 0.9);
  }}

  .nav-group {{ width: 100%; }}

  .nav-group-toggle {{
    width: 100%;
    text-align: left;
    display: inline-flex;
    align-items: center;
    justify-content: space-between;
    background: transparent;
    border: 0;
    padding: 6px 0;
    font-size: 13px;
    color: #6b7280;
    cursor: pointer;
  }}

  .nav-group-toggle:hover {{ color: #111827; }}

  .nav-group-toggle.nav-link-active {{
    color: #111827;
    font-weight: 600;
  }}

  .nav-group-caret {{
    transition: transform 180ms ease;
    opacity: 0.8;
  }}

  .nav-group[data-open="true"] .nav-group-caret {{
    transform: rotate(90deg);
  }}

  .nav-group-children {{
    display: none;
    padding-left: 14px;
    margin-top: 2px;
  }}

  .nav-group[data-open="true"] .nav-group-children {{
    display: block;
  }}

  body.nav-collapsed .nav-group-children {{
    display: none !important;
  }}
</style>

<script>
/* (script unchanged from your file) */
(function () {{
  var STORAGE_KEY = 'churchops_theme';
  var body = document.body;

  var LABEL_DARK = {js_label_dark!r};
  var LABEL_LIGHT = {js_label_light!r};

  function applyTheme(theme) {{
    if (theme === 'dark') {{
      body.classList.add('dark-mode');
    }} else {{
      body.classList.remove('dark-mode');
    }}
    var btn = document.getElementById('themeToggle');
    if (btn) {{
      btn.textContent = (theme === 'dark') ? ('☀️ ' + LABEL_LIGHT) : ('🌙 ' + LABEL_DARK);
    }}
  }}

  var saved = 'light';
  try {{
    var v = window.localStorage.getItem(STORAGE_KEY);
    if (v === 'dark' || v === 'light') saved = v;
  }} catch (e) {{}}

  applyTheme(saved);

  var toggleBtn = document.getElementById('themeToggle');
  if (toggleBtn) {{
    toggleBtn.addEventListener('click', function () {{
      var isDark = body.classList.contains('dark-mode');
      var next = isDark ? 'light' : 'dark';
      try {{
        window.localStorage.setItem(STORAGE_KEY, next);
      }} catch (e) {{}}
      applyTheme(next);
    }});
  }}
}})();

(function () {{
  function initGroup(groupName, toggleId, storageKey) {{
    var group = document.querySelector('.nav-group[data-group="' + groupName + '"]');
    if (!group) return;

    var btn = document.getElementById(toggleId);
    if (!btn) return;

    var defaultOpen = (btn.getAttribute('aria-expanded') === 'true');

    var saved = null;
    try {{
      saved = window.localStorage.getItem(storageKey);
    }} catch (e) {{}}

    var open = defaultOpen;
    if (saved === 'true') open = true;
    if (saved === 'false') open = false;

    function setOpen(next) {{
      group.setAttribute('data-open', next ? 'true' : 'false');
      btn.setAttribute('aria-expanded', next ? 'true' : 'false');
      try {{
        window.localStorage.setItem(storageKey, next ? 'true' : 'false');
      }} catch (e) {{}}
    }}

    setOpen(open);

    btn.addEventListener('click', function (e) {{
      e.preventDefault();
      e.stopPropagation();
      var isOpen = (group.getAttribute('data-open') === 'true');
      setOpen(!isOpen);
    }});
  }}

  window.addEventListener('load', function () {{
    initGroup('attendance', 'attendanceGroupToggle', 'churchops_nav_attendance_open');
    initGroup('programs', 'programsGroupToggle', 'churchops_nav_programs_open');
    initGroup('directory', 'directoryGroupToggle', 'churchops_nav_directory_open');
  }});
}})();

(function () {{
  var OPEN_AFTER_CLICK_MS = 180;

  var LABEL_MENU = {js_label_menu!r};
  var LABEL_CLOSE = {js_label_close!r};

  function isDesktop() {{
    return window.matchMedia('(min-width: 900px)').matches;
  }}

  function isCollapsed() {{
    return document.body.classList.contains('nav-collapsed');
  }}

  function setCollapsed(collapsed) {{
    document.body.classList.toggle('nav-collapsed', collapsed);
    updateFab();
  }}

  function openNav() {{
    setCollapsed(false);
  }}

  function closeNav() {{
    setCollapsed(true);
  }}

  function toggleNav() {{
    if (isCollapsed()) openNav();
    else closeNav();
  }}

  function updateFab() {{
    var fab = document.getElementById('navFab');
    if (!fab) return;

    var textEl = fab.querySelector('.nav-fab-text');

    // Mobile: reflect menu-open state (NOT nav-collapsed)
    if (!isDesktop()) {{
      var open = document.body.classList.contains('menu-open');
      if (textEl) textEl.textContent = open ? LABEL_CLOSE : LABEL_MENU;
      fab.setAttribute('aria-expanded', open ? 'true' : 'false');
      return;
    }}

    // Desktop: reflect collapsed state
    var collapsed = isCollapsed();
    if (textEl) textEl.textContent = collapsed ? LABEL_MENU : LABEL_CLOSE;
    fab.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
  }}

  function bindCollapsedStripClickToOpen() {{
    if (!isDesktop()) return;

    var sidebar = document.getElementById('appSidebar');
    if (!sidebar) return;

    sidebar.addEventListener(
      'click',
      function (e) {{
        if (!isCollapsed()) return;

        var a = (e.target && e.target.closest) ? e.target.closest('a[href]') : null;

        var groupToggle = (e.target && e.target.closest)
          ? e.target.closest('#programsGroupToggle, #attendanceGroupToggle, #directoryGroupToggle')
          : null;
        if (groupToggle) {{
          e.preventDefault();
          e.stopPropagation();
          openNav();
          return;
        }}

        if (a) {{
          e.preventDefault();
          e.stopPropagation();
          if (e.stopImmediatePropagation) e.stopImmediatePropagation();

          openNav();
          setTimeout(function () {{
            window.location.href = a.href;
          }}, OPEN_AFTER_CLICK_MS);
          return;
        }}

        openNav();
      }},
      true
    );
  }}

  function bindOutsideClickToClose() {{
    if (!isDesktop()) return;

    document.addEventListener('click', function (e) {{
      if (isCollapsed()) return;

      var sidebar = document.getElementById('appSidebar');
      var fab = document.getElementById('navFab');
      if (!sidebar) return;

      var target = e.target;

      if (sidebar.contains(target)) return;
      if (fab && fab.contains(target)) return;

      closeNav();
    }}, true);
  }}

  function bindKeyboardShortcuts() {{
    document.addEventListener('keydown', function (e) {{
      if (!isDesktop()) return;

      if (e.key === 'Escape') {{
        closeNav();
        return;
      }}

      var isMac = navigator.platform && /Mac/.test(navigator.platform);
      var metaOrCtrl = isMac ? e.metaKey : e.ctrlKey;

      if (metaOrCtrl && (e.key === 'm' || e.key === 'M')) {{
        e.preventDefault();
        toggleNav();
      }}
    }});
  }}

  function bindFabToggle() {{
    var fab = document.getElementById('navFab');
    if (!fab) return;

    var lastToggleAt = 0;

    function toggleMobileMenu(e) {{
      // iOS can fire touch + click; guard to prevent flicker
      var now = Date.now();
      if (now - lastToggleAt < 350) return;
      lastToggleAt = now;

      if (e) {{
        try {{ e.preventDefault(); }} catch (_) {{}}
        try {{ e.stopPropagation(); }} catch (_) {{}}
      }}

      document.body.classList.toggle('menu-open');
      updateFab();
    }}

    // Mobile-first: handle touchend (prevents click-after-touch double toggle)
    fab.addEventListener('touchend', function (e) {{
      if (!isDesktop()) toggleMobileMenu(e);
    }}, {{ passive: false }});

    fab.addEventListener('click', function (e) {{
      if (!isDesktop()) {{
        toggleMobileMenu(e);
        return;
      }}
      toggleNav();
    }});

    // When a nav link is clicked on mobile, close the drawer
    document.addEventListener('click', function (e) {{
      if (isDesktop()) return;
      if (!document.body.classList.contains('menu-open')) return;

      var a = (e.target && e.target.closest) ? e.target.closest('#appSidebar a[href]') : null;
      if (!a) return;

      document.body.classList.remove('menu-open');
      updateFab();
    }}, true);
  }}

  function init() {{
    bindFabToggle();

    if (isDesktop()) {{
      document.body.classList.remove('menu-open');
      setCollapsed(true);
    }} else {{
      setCollapsed(false);
    }}

    bindCollapsedStripClickToOpen();
    bindOutsideClickToClose();
    bindKeyboardShortcuts();
    updateFab();
  }}

  window.addEventListener('load', init);

  window.addEventListener('resize', function () {{
    if (!isDesktop()) {{
      document.body.classList.remove('nav-collapsed');
      updateFab();
    }} else {{
      document.body.classList.remove('menu-open');
      closeNav();
    }}
  }});
}})();
</script>
"""
    return html


def wrap_page(title: str, active: Optional[NavKey], body_html: str) -> str:
    nav_html = build_nav(active)

    footer_html = f"""
<footer class="app-footer">
  <div class="app-footer-inner">
    <div class="app-footer-left">
      <span class="footer-brand">ChurchOps</span>
      <span class="footer-separator">•</span>
      <span class="footer-tagline">{_t('footer.tagline')}</span>
    </div>
    <div class="app-footer-right">
      <span>©️ <span id="footerYear"></span></span>
      <span class="footer-separator">•</span>
      <span class="footer-powered">{_t('footer.built_by')} <span class="footer-rubari">Rubari Consulting Ltd.</span></span>
    </div>
  </div>
</footer>
<script>
(function () {{
  var el = document.getElementById('footerYear');
  if (el) el.textContent = new Date().getFullYear();
}})();
</script>
"""

    try:
        flashes = get_flashed_messages(with_categories=True)
    except Exception:
        flashes = []

    flash_html_parts = []
    for cat, msg in flashes:
        cat_norm = (cat or "info").lower()
        flash_html_parts.append(
            f"""
            <div class="co-flash co-flash-{cat_norm}">
              <strong>{escape(cat_norm.capitalize())}:</strong> {escape(msg)}
            </div>
            """.strip()
        )

    flash_html = ""
    if flash_html_parts:
        flash_html = f"""
        <div class="co-flashes" role="status" aria-live="polite">
          {''.join(flash_html_parts)}
        </div>
        """

    flash_autodismiss_js = """
<script>
(function () {
  var container = document.querySelector('.co-flashes');
  if (!container) return;

  var flashes = Array.prototype.slice.call(container.querySelectorAll('.co-flash'));
  if (!flashes.length) return;

  var DISMISS_MS = 3500;
  var ANIM_MS = 220;

  function dismiss(el) {
    try { el.style.transition = 'opacity ' + ANIM_MS + 'ms ease, transform ' + ANIM_MS + 'ms ease, max-height ' + ANIM_MS + 'ms ease, margin ' + ANIM_MS + 'ms ease, padding ' + ANIM_MS + 'ms ease'; } catch (e) {}
    el.style.opacity = '0';
    el.style.transform = 'translateY(-4px)';
    el.style.maxHeight = '0';
    el.style.marginTop = '0';
    el.style.marginBottom = '0';
    el.style.paddingTop = '0';
    el.style.paddingBottom = '0';

    window.setTimeout(function () {
      if (el && el.parentNode) el.parentNode.removeChild(el);

      var remaining = container.querySelectorAll('.co-flash');
      if (!remaining || remaining.length === 0) {
        if (container && container.parentNode) container.parentNode.removeChild(container);
      }
    }, ANIM_MS + 30);
  }

  window.setTimeout(function () {
    flashes.forEach(dismiss);
  }, DISMISS_MS);
})();
</script>
""".strip()

    try:
        csrf_token = generate_csrf()
    except Exception:
        csrf_token = ""

    page_lang = _get_lang()

    return f"""<!doctype html>
<html lang="{escape(page_lang)}">
<head>
    <meta charset="utf-8" />
    <title>{title}</title>
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="csrf-token" content="{csrf_token}" />
    <link rel="stylesheet" href="/static/style.css?v=3" />
    <link rel="stylesheet" href="/static/admin.css?v=1" />
    <style>
      .co-flashes {{
        margin: 14px 0 6px;
        padding: 0 18px;
      }}
      .co-flash {{
        margin: 0 0 10px;
        padding: 10px 12px;
        border-radius: 12px;
        background: rgba(255,255,255,.9);
        border: 1px solid rgba(148,163,184,.45);
        box-shadow: 0 10px 22px rgba(15,23,42,.06);
      }}
      body.dark-mode .co-flash {{
        background: rgba(2,6,23,.85);
        border-color: rgba(51,65,85,.8);
        color: #e5e7eb;
      }}
      .co-flash-success {{
        border-color: rgba(16,185,129,.45);
      }}
      .co-flash-error {{
        border-color: rgba(239,68,68,.50);
      }}
      .co-flash-warning {{
        border-color: rgba(245,158,11,.55);
      }}
    </style>
</head>
<body>
    {nav_html}
    <main class="page-body">
        {flash_html}
        {flash_autodismiss_js}
        {body_html}
    </main>
    {footer_html}

<script>
(function () {{
  function getToken() {{
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
  }}

  function injectIntoForms() {{
    var token = getToken();
    if (!token) return;

    var forms = document.querySelectorAll('form[method="post"], form[method="POST"]');
    forms.forEach(function (form) {{
      if (form.querySelector('input[name="csrf_token"]')) return;

      var inp = document.createElement('input');
      inp.type = 'hidden';
      inp.name = 'csrf_token';
      inp.value = token;
      form.appendChild(inp);
    }});
  }}

  async function fetchWithCSRF(url, options) {{
    options = options || {{}};
    options.headers = options.headers || {{}};

    if (!('X-CSRFToken' in options.headers) && !('x-csrftoken' in options.headers)) {{
      options.headers['X-CSRFToken'] = getToken();
    }}

    return fetch(url, options);
  }}

  window.ChurchOpsCSRF = {{
    getToken: getToken,
    injectIntoForms: injectIntoForms,
    fetch: fetchWithCSRF
  }};

  window.addEventListener('load', function () {{
    injectIntoForms();
  }});
}})();
</script>

</body>
</html>
"""