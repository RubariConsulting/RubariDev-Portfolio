# backend/churchops/routes/home.py

from __future__ import annotations

from datetime import datetime, date
from flask import Blueprint, redirect, session, request
from flask_login import current_user

# Reuse the same landing logic you already have in auth.py
from .auth import _default_landing_for

# Read the live permissions configuration
from churchops.access_control import PERMISSIONS

home_bp = Blueprint("home", __name__)

# ----------------------------
# Language (EN/FR) – server-side
# ----------------------------
_LANGS = ("en", "fr")

_I18N: dict[str, dict[str, str]] = {
    "en": {
        "Welcome to ChurchOps": "Welcome to ChurchOps",
        "Welcome": "Welcome",
        "ChurchOps · Church operations. Simplified.": "ChurchOps · Church operations. Simplified.",
        "Intro": (
            "This is your ChurchOps home. From here you can jump into your workspace "
            "based on your role and department, and keep a clear view of the areas you oversee."
        ),
        "Your profile": "Your profile",
        "Username:": "Username:",
        "Role:": "Role:",
        "Department:": "Department:",
        "Last login:": "Last login:",
        "Not recorded": "Not recorded",
        "Quick access": "Quick access",
        "What is ChurchOps?": "What is ChurchOps?",
        "What is ChurchOps text 1": (
            "ChurchOps helps pastors, admins and department heads keep a simple, "
            "real-time view of finance, attendance and volunteer teams."
        ),
        "What is ChurchOps text 2": (
            "It runs well even on modest hardware and simple networks — "
            "designed for practical, week-in week-out church operations."
        ),
        "You have access to": "You have access to",
        "Access hint": (
            "Based on your current permissions. Changes can be made in "
            "Settings > Access control by an admin."
        ),
        "Recently used": "Recently used",
        "Recently used hint": "Your last few modules in ChurchOps.",
        "No recent modules": "When you start using modules, your last few will show here.",
        "No recent permitted": "No recent modules with your current permissions.",
        "No quick links": "(No quick links yet. Contact your admin.)",
        "No modules granted": "(No modules currently granted – please contact your admin.)",
        "Announcements": "Announcements",
        "About Rubari Consulting": "About Rubari Consulting",
        "Go to my workspace": "Go to my workspace",
        "Logout": "Logout",
        "Dark": "Dark",
        "Light": "Light",
        "EN": "EN",
        "FR": "FR",
        "Admin": "Admin",
        "Pastor": "Pastor",
        "Head of Department": "Head of Department",
        "Minister": "Minister",
    },
    "fr": {
        "Welcome to ChurchOps": "Bienvenue sur ChurchOps",
        "Welcome": "Bienvenue",
        "ChurchOps · Church operations. Simplified.": "ChurchOps · Opérations d’église. Simplifiées.",
        "Intro": (
            "Voici votre accueil ChurchOps. Accédez à votre espace selon votre rôle "
            "et votre département, et gardez une vue claire sur les domaines que vous supervisez."
        ),
        "Your profile": "Votre profil",
        "Username:": "Nom d’utilisateur :",
        "Role:": "Rôle :",
        "Department:": "Département :",
        "Last login:": "Dernière connexion :",
        "Not recorded": "Non enregistré",
        "Quick access": "Accès rapide",
        "What is ChurchOps?": "C’est quoi ChurchOps ?",
        "What is ChurchOps text 1": (
            "ChurchOps aide les pasteurs, admins et responsables à garder une vue simple "
            "et en temps réel des finances, de la présence et des équipes."
        ),
        "What is ChurchOps text 2": (
            "Fonctionne bien même sur du matériel modeste — "
            "pensé pour l’opérationnel semaine après semaine."
        ),
        "You have access to": "Vous avez accès à",
        "Access hint": (
            "Selon vos permissions. Un admin peut modifier via "
            "Paramètres > Contrôle d’accès."
        ),
        "Recently used": "Récemment utilisé",
        "Recently used hint": "Vos derniers modules utilisés.",
        "No recent modules": "Dès que vous utilisez des modules, vos derniers apparaîtront ici.",
        "No recent permitted": "Aucun module récent avec vos permissions actuelles.",
        "No quick links": "(Aucun accès rapide. Contactez votre admin.)",
        "No modules granted": "(Aucun module accordé — contactez votre admin.)",
        "Announcements": "Annonces",
        "About Rubari Consulting": "À propos de Rubari Consulting",
        "Go to my workspace": "Aller à mon espace",
        "Logout": "Déconnexion",
        "Dark": "Sombre",
        "Light": "Clair",
        "EN": "EN",
        "FR": "FR",
        "Admin": "Admin",
        "Pastor": "Pasteur",
        "Head of Department": "Chef de département",
        "Minister": "Ministre",
    },
}


def _lang() -> str:
    try:
        v = (session.get("lang") or "en").strip().lower()
    except Exception:
        v = "en"
    return "fr" if v == "fr" else "en"


def _t(key: str) -> str:
    lang = _lang()
    table = _I18N.get(lang, {})
    if key in table:
        return table[key]
    # fallback to EN
    table_en = _I18N.get("en", {})
    return table_en.get(key, key)


@home_bp.route("/lang/<lang>")
def set_lang(lang: str):
    """
    Set UI language for the current session and return to the previous page.
    """
    lang = (lang or "").strip().lower()
    if lang not in _LANGS:
        lang = "en"
    try:
        session["lang"] = lang
    except Exception:
        pass

    ref = request.headers.get("Referer") or ""
    if ref:
        return redirect(ref)
    return redirect("/")


# Central map of feature keys → (href, label)
MODULE_PATHS: dict[str, tuple[str, str]] = {
    "overview": ("/dashboard", "Overview"),
    "collections": ("/collections/summary", "Collections"),
    "expenses": ("/expenses/summary", "Expenses"),
    "attendance": ("/attendance/summary", "Attendance"),
    "fellowships": ("/fellowships/attendance", "Fellowships"),
    "followups": ("/followups", "Follow-ups"),
    "volunteers": ("/volunteers/summary", "Volunteers"),
    "settings": ("/settings/access-control", "Settings"),
}

# Labels used for “You have access to”
FEATURE_LABELS: dict[str, str] = {
    "collections": "Collections",
    "expenses": "Expenses",
    "attendance": "Attendance",
    "fellowships": "Fellowships",
    "followups": "Follow-ups",
    "volunteers": "Volunteers",
    "settings": "Settings",
}

# Small icons for each module
FEATURE_ICONS: dict[str, str] = {
    "collections": "💰",
    "expenses": "💳",
    "attendance": "🧍‍♀️",
    "fellowships": "🏠",
    "followups": "🔄",
    "volunteers": "🤝",
    "settings": "⚙️",
    "overview": "📊",
}


def _role_display(role: str) -> str:
    """Pretty label for the role."""
    role = (role or "").lower()
    if role == "admin":
        return _t("Admin")
    if role == "pastor":
        return _t("Pastor")
    if role == "hod":
        return _t("Head of Department")
    if role == "minister":
        return _t("Minister")
    return role.capitalize() if role else "—"


def _normalize_dept(dept: str) -> str:
    """
    Normalize department names to the keys used in PERMISSIONS["departments"].
    (Must stay in sync with access_control.access_control._normalize_dept.)
    """
    if not dept:
        return ""
    dept = dept.strip().lower()

    if dept.startswith("finance"):
        return "finance"
    if dept.startswith("usher"):
        return "ushering"
    if "house" in dept and "fellow" in dept:
        return "house_fellowship"

    return dept


def _resolve_perms_block(role: str, dept: str) -> dict:
    """
    Shared helper: figure out what permission block applies
    to this user (role-level or department-level).
    """
    role_key = (role or "").lower()
    dept_key = _normalize_dept(dept or "")

    if role_key in ("admin", "pastor"):
        return PERMISSIONS.get(role_key, {}) or {}
    if role_key in ("hod", "minister") and dept_key:
        return PERMISSIONS.get("departments", {}).get(dept_key, {}) or {}
    return {}


def _compute_access_items(role: str, dept: str) -> list[tuple[str, str]]:
    """
    Return a list of (feature_key, label) for modules the user can access.
    This feeds the “You have access to” list and profile summary.
    """
    perms_block = _resolve_perms_block(role, dept)
    items: list[tuple[str, str]] = []

    for key, label in FEATURE_LABELS.items():
        feat = perms_block.get(key, {}) or {}
        can_view = bool(feat.get("view"))
        can_edit = bool(feat.get("edit"))
        if not (can_view or can_edit):
            continue
        items.append((key, label))

    return items


def _quick_access_links(role: str, dept: str) -> str:
    """
    Build dynamic quick-access links for the profile card,
    driven by the same PERMISSIONS config.
    """
    perms_block = _resolve_perms_block(role, dept)

    links: list[str] = []

    for key, (href, label) in MODULE_PATHS.items():
        feat = perms_block.get(key, {}) or {}
        if feat.get("view") or feat.get("edit"):
            if key == "overview":
                continue
            icon = FEATURE_ICONS.get(key, "•")
            links.append(
                f'<li><span class="quick-link-icon">{icon}</span>'
                f'<a href="{href}" class="quick-link">{label}</a></li>'
            )

    if not links:
        return f'<li class="muted">{_t("No quick links")}</li>'

    return "".join(links)


def _recent_modules_html(role: str, dept: str, recent_keys: list[str]) -> str:
    """
    Render the 'Recently used' list based on the keys stored in session
    and filtered by current permissions.
    """
    if not recent_keys:
        return f'<li class="muted">{_t("No recent modules")}</li>'

    perms_block = _resolve_perms_block(role, dept)
    items: list[str] = []

    for key in recent_keys:
        if key not in MODULE_PATHS:
            continue
        feat = perms_block.get(key, {}) or {}
        if not (feat.get("view") or feat.get("edit")):
            continue
        href, label = MODULE_PATHS[key]
        icon = FEATURE_ICONS.get(key, "•")
        items.append(
            f'<li><span class="quick-link-icon">{icon}</span>'
            f'<a href="{href}" class="quick-link">{label}</a></li>'
        )

    if not items:
        return f'<li class="muted">{_t("No recent permitted")}</li>'

    return "".join(items)


@home_bp.route("/")
def root():
    """
    Landing page:
    - If not logged in → /login
    - If logged in → standalone homepage (no sidebar) WITH branding header
    """
    if not current_user.is_authenticated:
        return redirect("/login")

    target_url = _default_landing_for(current_user)  # type: ignore[arg-type]

    username = getattr(current_user, "username", "") or "User"
    role = getattr(current_user, "role", "") or ""
    dept = getattr(current_user, "department", "") or ""

    last_login_raw = getattr(current_user, "last_login", None)
    if isinstance(last_login_raw, datetime):
        last_login_str = last_login_raw.strftime("%Y-%m-%d %H:%M")
    elif isinstance(last_login_raw, date):
        last_login_str = last_login_raw.strftime("%Y-%m-%d")
    else:
        last_login_str = _t("Not recorded")

    role_label = _role_display(role)
    dept_label = dept if dept else "—"

    access_items = _compute_access_items(role, dept)
    access_labels = [label for _key, label in access_items]

    if access_items:
        access_html_parts: list[str] = []
        for key, label in access_items:
            icon = FEATURE_ICONS.get(key, "•")
            access_html_parts.append(
                f"<li><span class=\"quick-link-icon\">{icon}</span>{label}</li>"
            )
        access_html = "".join(access_html_parts)
    else:
        access_html = f"<li>{_t('No modules granted')}</li>"

    has_real_modules = bool(access_labels)

    if has_real_modules:
        if len(access_labels) == 1:
            modules_phrase = access_labels[0]
        elif len(access_labels) == 2:
            modules_phrase = " and ".join(access_labels)
        else:
            modules_phrase = ", ".join(access_labels[:-1]) + f" and {access_labels[-1]}"
    else:
        modules_phrase = ""

    role_key = (role or "").lower()
    if not has_real_modules:
        profile_summary = (
            f"{username} is set up as {role_label} in ChurchOps, but no modules have "
            "been granted yet. An admin should update the access control settings if this "
            "does not match the intended responsibilities."
        )
    elif role_key in ("admin", "pastor"):
        profile_summary = (
            f"{username} is configured as {role_label} with broad oversight of {modules_phrase}. "
            "This account is intended for leading and reviewing the overall operations of the church."
        )
    elif role_key in ("hod", "head of department", "minister"):
        dept_phrase = dept_label if dept_label != "—" else "their department"
        profile_summary = (
            f"{username} serves as {role_label} for {dept_phrase}, with access to {modules_phrase}. "
            "This setup supports day-to-day coordination and reporting within that area."
        )
    else:
        base_role = role_label if role_label != "—" else "a team member"
        profile_summary = (
            f"{username} is set up as {base_role} with access to {modules_phrase}. "
            "Permissions are focused on the areas this user directly works with."
        )

    quick_links_html = _quick_access_links(role, dept)

    recent_keys = session.get("recent_modules", [])
    if not isinstance(recent_keys, list):
        recent_keys = []
    recent_html = _recent_modules_html(role, dept, recent_keys)

    current_lang = _lang()
    next_lang = "fr" if current_lang == "en" else "en"
    lang_btn_label = _t("FR") if next_lang == "fr" else _t("EN")

    logout_header = f"""
    <div class="home-top-right">
        <a href="/app/lang/{next_lang}" class="lang-toggle-btn">{lang_btn_label}</a>
        <button id="themeToggle" class="theme-toggle-btn" type="button">🌙 {_t("Dark")}</button>
        <span class="username-label">{username}</span>
        <a href="/logout" class="logout-link">{_t("Logout")}</a>
    </div>
    """

    brand_header = """
    <header class="home-brandbar">
      <a class="home-brand" href="/dashboard" aria-label="ChurchOps home">
        <img class="home-brand-logo" src="/static/brand/logo.svg" alt="ChurchOps">
      </a>
    </header>
    """

    html = f"""
<!doctype html>
<html lang="{current_lang}">
<head>
  <meta charset="utf-8">
  <title>{_t("Welcome to ChurchOps")}</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">

  <!-- IMPORTANT: bump cache buster when updating this page -->
  <link rel="stylesheet" href="/static/style.css?v=6">

  <style>
    :root {{
        --bg: #f4f5fb;
        --card-bg: #ffffff;
        --card-border: rgba(148, 163, 184, 0.35);
        --text-main: #111827;
        --text-muted: #6b7280;
        --link-color: #4f46e5;
        --navy: #0F2A44;
        --teal: #0FA3A9;
    }}

    body {{
        background: var(--bg);
        color: var(--text-main);
    }}

    body.dark-mode {{
        --bg: #020617;
        --card-bg: #020617;
        --card-border: rgba(51, 65, 85, 0.9);
        --text-main: #e5e7eb;
        --text-muted: #9ca3af;
        --link-color: #a5b4fc;
    }}

    .home-brandbar {{
        position: sticky;
        top: 0;
        z-index: 40;
        background: rgba(244,245,251,0.86);
        backdrop-filter: blur(10px);
        border-bottom: 1px solid var(--card-border);
    }}
    body.dark-mode .home-brandbar {{
        background: rgba(2,6,23,0.86);
    }}

    .home-brand {{
        max-width: 1100px;
        width: min(1100px, 92%);
        margin: 0 auto;
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 12px 0;
        text-decoration: none;
        color: var(--text-main);

        background: transparent;
        border: 0;
        box-shadow: none;
        border-radius: 0;
    }}

    .home-brand-logo {{
        height: 40px;
        width: auto;
        display: block;
        object-fit: contain;

        background: transparent !important;
        border: 0 !important;
        box-shadow: none !important;
        border-radius: 0 !important;
        padding: 0 !important;
        margin: 0 !important;
    }}

    .home-shell {{
        max-width: 1100px;
        margin: 2rem auto 3.5rem auto;
    }}

    .home-hero {{
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 1.75rem;
        margin-bottom: 2rem;
    }}

    .home-hero-title {{
        margin-bottom: 0.25rem;
    }}

    .home-tagline {{
        font-size: 0.9rem;
        color: var(--text-muted);
        margin-bottom: 0.4rem;
    }}

    .home-intro {{
        font-size: 0.95rem;
        color: #4b5563;
        max-width: 520px;
    }}

    body.dark-mode .home-intro {{
        color: var(--text-muted);
    }}

    .summary-card {{
        background: var(--card-bg);
        border: 1px solid var(--card-border);
        box-shadow: 0 10px 25px rgba(15, 23, 42, 0.04);
        transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
    }}

    .summary-card:hover {{
        transform: translateY(-2px);
        box-shadow: 0 18px 35px rgba(15, 23, 42, 0.15);
        border-color: rgba(79, 70, 229, 0.45);
    }}

    .home-profile-card {{
        min-width: 260px;
    }}

    .profile-lines {{
        margin-top: 0.5rem;
        font-size: 0.9rem;
        color: #374151;
    }}

    body.dark-mode .profile-lines {{
        color: var(--text-main);
    }}

    .profile-lines p {{
        margin: 0 0 0.25rem 0;
    }}

    .profile-summary {{
        margin-top: 0.75rem;
        font-size: 0.9rem;
        color: #4b5563;
    }}

    body.dark-mode .profile-summary {{
        color: var(--text-muted);
    }}

    .profile-quick-heading {{
        margin-top: 1.1rem;
        font-size: 0.85rem;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: var(--text-muted);
    }}

    .profile-quick-list {{
        margin-top: 0.35rem;
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        column-gap: 1.0rem;
    }}

    .profile-quick-list li {{
        margin-bottom: 0.1rem;
        list-style: none;
    }}

    .quick-link-icon {{
        display: inline-block;
        width: 1.2rem;
        text-align: center;
        margin-right: 0.15rem;
    }}

    .quick-link {{
        text-decoration: none;
        color: var(--link-color);
        font-size: 0.9rem;
    }}

    .quick-link:hover {{
        text-decoration: underline;
    }}

    .landing-row {{
        margin-top: 1.75rem;
    }}

    .landing-list {{
        padding-left: 1.1rem;
        margin: 0.3rem 0 0.75rem 0;
        font-size: 0.95rem;
        color: #374151;
    }}

    body.dark-mode .landing-list {{
        color: var(--text-main);
    }}

    .landing-list li {{
        margin-bottom: 0.25rem;
    }}

    .landing-actions {{
        margin-top: 2.2rem;
    }}

    .home-top-right {{
        position: fixed;
        top: 18px;
        right: 24px;
        display: flex;
        align-items: center;
        gap: 12px;
        font-size: 14px;
        color: var(--text-muted);
        z-index: 60;
    }}

    .logout-link {{
        color: var(--link-color);
        font-weight: 600;
        text-decoration: none;
    }}

    .logout-link:hover {{
        text-decoration: underline;
    }}

    .username-label {{
        font-weight: 500;
        color: var(--text-main);
    }}

    .theme-toggle-btn,
    .lang-toggle-btn {{
        border-radius: 999px;
        padding: 4px 10px;
        font-size: 12px;
        border: 1px solid var(--card-border);
        background: var(--card-bg);
        color: var(--text-main);
        cursor: pointer;
        text-decoration: none;
        line-height: 1.6;
        font-weight: 700;
    }}

    .theme-toggle-btn:hover,
    .lang-toggle-btn:hover {{
        box-shadow: 0 6px 18px rgba(15, 23, 42, 0.18);
    }}

    @media (max-width: 900px) {{
        .home-shell {{
            margin: 1.5rem auto 2rem auto;
            padding: 0 1rem;
        }}
        .home-hero {{
            flex-direction: column;
        }}
        .home-profile-card {{
            width: 100%;
        }}
        .home-top-right {{
            top: 10px;
            right: 12px;
        }}
    }}
  </style>
</head>
<body>

  {brand_header}
  {logout_header}

  <div class="page-container home-shell">
    <section class="page-section">

      <div class="home-hero">
        <div>
          <h1 class="home-hero-title">{_t("Welcome")}, {username}</h1>
          <div class="home-tagline">{_t("ChurchOps · Church operations. Simplified.")}</div>
          <p class="home-intro">{_t("Intro")}</p>
        </div>

        <div class="summary-card home-profile-card">
          <h3>{_t("Your profile")}</h3>
          <div class="profile-lines">
            <p><strong>{_t("Username:")}</strong> {username}</p>
            <p><strong>{_t("Role:")}</strong> {role_label}</p>
            <p><strong>{_t("Department:")}</strong> {dept_label}</p>
            <p><strong>{_t("Last login:")}</strong> {last_login_str}</p>
          </div>
          <p class="profile-summary">
            {profile_summary}
          </p>
          <h4 class="profile-quick-heading">{_t("Quick access")}</h4>
          <ul class="landing-list profile-quick-list">
            {quick_links_html}
          </ul>
        </div>
      </div>

      <div class="summary-cards summary-cards-3 landing-row">
        <div class="summary-card">
          <h2>{_t("What is ChurchOps?")}</h2>
          <p>{_t("What is ChurchOps text 1")}</p>
          <p class="muted">{_t("What is ChurchOps text 2")}</p>
        </div>

        <div class="summary-card">
          <h2>{_t("You have access to")}</h2>
          <ul class="landing-list">
            {access_html}
          </ul>
          <p class="muted">{_t("Access hint")}</p>
        </div>

        <div class="summary-card">
          <h2>{_t("Recently used")}</h2>
          <p class="muted">{_t("Recently used hint")}</p>
          <ul class="landing-list">
            {recent_html}
          </ul>
        </div>
      </div>

      <div class="summary-cards summary-cards-2 landing-row">
        <div class="summary-card">
          <h2>{_t("Announcements")}</h2>
          <ul class="landing-list">
            <li><strong>Pilot:</strong> Finance, Attendance, Volunteers and Follow-ups are live.</li>
            <li><strong>Next:</strong> House fellowship tools and mobile-friendly reports.</li>
            <li><strong>Support:</strong> Managed by Rubari Consulting — feedback is welcome.</li>
          </ul>
        </div>

        <div class="summary-card">
          <h2>{_t("About Rubari Consulting")}</h2>
          <p>
            Rubari Consulting designs practical tools for churches and community organisations,
            with a focus on clear data, automation and simple interfaces.
          </p>
          <p class="muted">
            As the pilot runs, more features, documentation and support options will be added.
          </p>
        </div>
      </div>

      <div class="landing-actions">
        <a href="{target_url}" class="btn btn-primary">
          {_t("Go to my workspace")}
        </a>
      </div>

    </section>
  </div>

  <script>
    (function() {{
      var STORAGE_KEY = 'churchops_theme';
      var body = document.body;

      function applyTheme(theme) {{
        if (theme === 'dark') {{
          body.classList.add('dark-mode');
        }} else {{
          body.classList.remove('dark-mode');
        }}
        var btn = document.getElementById('themeToggle');
        if (btn) {{
          btn.textContent = theme === 'dark' ? '☀️ {_t("Light")}' : '🌙 {_t("Dark")}';
        }}
      }}

      var saved = null;
      try {{
        saved = window.localStorage.getItem(STORAGE_KEY);
      }} catch (e) {{}}

      if (saved !== 'dark' && saved !== 'light') {{
        saved = 'light';
      }}
      applyTheme(saved);

      var toggleBtn = document.getElementById('themeToggle');
      if (toggleBtn) {{
        toggleBtn.addEventListener('click', function() {{
          var isDark = body.classList.contains('dark-mode');
          var next = isDark ? 'light' : 'dark';
          try {{
            window.localStorage.setItem(STORAGE_KEY, next);
          }} catch (e) {{}}
          applyTheme(next);
        }});
      }}
    }})();
  </script>
</body>
</html>
"""
    return html