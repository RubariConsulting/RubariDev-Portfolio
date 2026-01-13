# backend/churchops/routes/anniversaries.py

from __future__ import annotations

import csv
import re
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from flask import Blueprint, abort, make_response, redirect, request, url_for, session, current_app, g
from flask_login import current_user, login_required
from markupsafe import escape

from churchops.layout import build_nav

# -----------------------------
# Constants
# -----------------------------

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

anniversaries_bp = Blueprint("anniversaries", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]

# Legacy (global) fallback – keep, but do NOT prefer
DIRECTORY_FILE = BASE_DIR / "directory_data.json"

# -----------------------------
# Tenant-scoped storage
# -----------------------------


def _tenant_slug() -> str:
    try:
        slug = getattr(g, "tenant_slug", None)
        if slug:
            s = str(slug).strip().lower()
            return s or "demo"
    except Exception:
        pass

    # g.tenant_id may be numeric; only accept it if it looks like a slug
    try:
        tid = getattr(g, "tenant_id", None)
        if tid is not None:
            s = str(tid).strip().lower()
            if s and not s.isdigit():
                return s
    except Exception:
        pass

    try:
        st = session.get("tenant_slug") or session.get("tenant_id")
        if st:
            s = str(st).strip().lower()
            if s and not s.isdigit():
                return s
    except Exception:
        pass

    return "demo"


def _tenant_dir() -> Path:
    try:
        base = Path(current_app.instance_path)
    except Exception:
        base = Path(".") / "instance"

    td = base / "tenants" / _tenant_slug()
    td.mkdir(parents=True, exist_ok=True)
    return td


def _tenant_file(filename: str) -> Path:
    return _tenant_dir() / filename


TENANT_DIRECTORY_FILE = "directory_data.json"

# -----------------------------
# Helpers: normalize
# -----------------------------


# -----------------------------
# Language helpers (EN/FR)
# -----------------------------

def _lang() -> str:
    try:
        v = (session.get("lang") or "en").strip().lower()
        return "fr" if v == "fr" else "en"
    except Exception:
        return "en"


def _apply_i18n(html: str) -> str:
    """Very small, route-local i18n: translate key UI strings when lang=fr.

    NOTE: We deliberately avoid touching URLs/attrs by stashing href/src/action first.
    """
    if _lang() != "fr":
        return html

    # Temporarily stash href/src/action attribute values so we don't translate inside URLs.
    stash: list[str] = []

    def _stash_attr(m: re.Match) -> str:
        stash.append(m.group(0))
        return f"__ATTR_STASH_{len(stash)-1}__"

    html2 = re.sub(
        r"\b(?:href|src|action)=(['\"])([\s\S]*?)\1",
        _stash_attr,
        html,
        flags=re.IGNORECASE,
    )

    # Phrase map (longest-first)
    phrases: list[tuple[str, str]] = [
        ("Wedding Anniversaries", "Anniversaires de mariage"),
        ("Couples with recorded wedding anniversaries, sorted by date (month/day).", "Couples avec des anniversaires de mariage enregistrés, triés par date (mois/jour)."),

        ("UPCOMING ANNIVERSARIES (NEXT 30 DAYS)", "ANNIVERSAIRES À VENIR (PROCHAINS 30 JOURS)"),
        ("Upcoming anniversaries (next 30 days)", "Anniversaires à venir (prochains 30 jours)"),

        ("Add new anniversary entry", "Ajouter un anniversaire"),
        ("Open full upcoming anniversaries view", "Ouvrir la liste complète des anniversaires à venir"),
        ("Download anniversaries as CSV", "Télécharger les anniversaires (CSV)"),
        ("Copy WhatsApp anniversaries text for this month", "Copier le texte WhatsApp des anniversaires de ce mois"),
        ("Download CURRENT view as CSV", "Télécharger la vue ACTUELLE (CSV)"),
        ("Import anniversaries from CSV", "Importer des anniversaires (CSV)"),

        ("Filter by anniversary month:", "Filtrer par mois d'anniversaire :"),
        ("Search:", "Rechercher :"),

        ("Showing anniversaries for", "Affichage des anniversaires pour"),
        ("Sorted by", "Trié par"),
        ("anniversary (month/day)", "anniversaire (mois/jour)"),

        ("COUPLE", "COUPLE"),
        ("DEPARTMENT", "DÉPARTEMENT"),
        ("ANNIVERSARY", "ANNIVERSAIRE"),
        ("PHONE", "TÉLÉPHONE"),
        ("EMAIL", "COURRIEL"),
        ("ACTIONS", "ACTIONS"),

        ("View", "Voir"),
        ("View only", "Voir uniquement"),

        ("Page", "Page"),
        ("of", "sur"),
        ("Previous", "Précédent"),
        ("Next", "Suivant"),
    ]

    for en, fr in sorted(phrases, key=lambda x: len(x[0]), reverse=True):
        pat = re.compile(re.escape(en), re.IGNORECASE)
        html2 = pat.sub(fr, html2)

    # Translate common select option values without breaking other occurrences
    html2 = re.sub(r">\s*All\s*<", ">Tous<", html2)
    html2 = re.sub(r">\s*Apply\s*<", ">Appliquer<", html2)
    html2 = re.sub(r">\s*Reset\s*<", ">Réinitialiser<", html2)

    # Restore stashed attributes
    for i, raw in enumerate(stash):
        html2 = html2.replace(f"__ATTR_STASH_{i}__", raw)

    return html2


def _inject_center_css(html: str) -> str:
    """Ensure the content container stays centered (EN and FR)."""
    css = (
        "<style id=\"anniv-center-fix\">\n"
        ".page-container.anniv-layout { max-width: 1100px; margin-left: auto; margin-right: auto; }\n"
        ".page-container.anniv-layout > h1 { text-align: center; }\n"
        ".page-container.anniv-layout > p.subtitle { text-align: center; }\n"
        "</style>\n"
    )
    if "anniv-center-fix" in html:
        return html
    if "</head>" in html:
        return html.replace("</head>", css + "</head>", 1)
    return css + html


def _finalize_html(html: str) -> str:
    html = _inject_center_css(html)
    html = _apply_i18n(html)
    return html

def _normalize_name(value: str | None) -> str:
    return (value or "").strip()


# -----------------------------
# Couple helpers (spouse support)
# -----------------------------


def _spouse_first(row: Dict[str, Any]) -> str:
    return _normalize_name(row.get("spouse_first_name"))


def _spouse_last(row: Dict[str, Any]) -> str:
    return _normalize_name(row.get("spouse_last_name"))


def _couple_display(row: Dict[str, Any]) -> str:
    """
    Display format:
      Doe, John & Jane
      OR Doe, John & Smith, Jane (if different last names)
    Falls back gracefully if spouse is missing.
    """
    fn1 = _normalize_name(row.get("first_name"))
    ln1 = _normalize_name(row.get("last_name"))
    fn2 = _spouse_first(row)
    ln2 = _spouse_last(row)

    if not fn2 and not ln2:
        return f"{ln1}, {fn1}".strip(", ").strip()

    if ln2 and ln1 and ln2.lower() != ln1.lower():
        return f"{ln1}, {fn1} & {ln2}, {fn2}".strip()

    last = ln1 or ln2
    return f"{last}, {fn1} & {fn2}".strip(", ").strip()


# -----------------------------
# Role / permission helpers
# -----------------------------


def _current_role() -> str:
    try:
        return (getattr(current_user, "role", "") or "").lower().strip()
    except Exception:
        return ""


def _current_department() -> str:
    try:
        return (getattr(current_user, "department", "") or "").strip().lower()
    except Exception:
        return ""


def _can_edit_directory() -> bool:
    role = _current_role()
    return role in {"admin", "pastor"}


def _mask_phone_email_for_minister() -> bool:
    return _current_role() == "minister"


# -----------------------------
# Helpers: load / save JSON (tenant-scoped)
# -----------------------------


def _load_directory() -> List[Dict[str, Any]]:
    tenant_path = _tenant_file(TENANT_DIRECTORY_FILE)

    # tenant-first
    if tenant_path.exists():
        try:
            with tenant_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    # legacy fallback
    if DIRECTORY_FILE.exists():
        try:
            with DIRECTORY_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    return []


def _save_directory(rows: List[Dict[str, Any]]) -> None:
    tenant_path = _tenant_file(TENANT_DIRECTORY_FILE)
    try:
        tenant_path.parent.mkdir(parents=True, exist_ok=True)
        with tenant_path.open("w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# -----------------------------
# Anniversary parsing / handling
# -----------------------------


def _directory_row_anniversary_raw(row: Dict[str, Any]) -> str:
    """
    Get an anniversary string from a directory row.

    Supports:
      - row['wedding_anniversary'] or row['anniversary'] as string:
          DD-MM, DD/MM, YYYY-MM-DD, ISO etc
      - or row['anniv_day'] + row['anniv_month'] as ints/strings
    """
    a = row.get("wedding_anniversary") or row.get("anniversary")
    if isinstance(a, str):
        s = a.strip()
        if s:
            return s

    day = row.get("anniv_day")
    month = row.get("anniv_month")
    try:
        if day is None or month is None:
            return ""
        dd = int(day)
        mm = int(month)
        if not (1 <= dd <= 31 and 1 <= mm <= 12):
            return ""
        return f"{dd:02d}-{mm:02d}"
    except Exception:
        return ""


def _parse_dd_mm(raw: str | None) -> tuple[int | None, int | None]:
    if not raw:
        return (None, None)

    s = raw.strip()
    if not s:
        return (None, None)

    if "T" in s:
        s = s.split("T", 1)[0]

    s = s.replace("/", "-")
    parts = s.split("-")

    try:
        if len(parts) == 2:
            dd_str, mm_str = parts
        elif len(parts) == 3:
            if len(parts[0]) == 4:
                _, mm_str, dd_str = parts
            else:
                dd_str, mm_str, _ = parts
        else:
            return (None, None)

        dd = int(dd_str)
        mm = int(mm_str)
        if not (1 <= dd <= 31 and 1 <= mm <= 12):
            return (None, None)
        return (dd, mm)
    except Exception:
        return (None, None)


def _to_dd_mm(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw.strip()
    if not s:
        return ""
    dd, mm = _parse_dd_mm(s)
    if dd is not None and mm is not None:
        return f"{dd:02d}-{mm:02d}"
    return s


def _sort_key(raw: str | None) -> tuple[int, int]:
    dd, mm = _parse_dd_mm(raw)
    if dd is None or mm is None:
        return (99, 99)
    return (mm, dd)


def _format_for_display(raw: str | None) -> str:
    dd, mm = _parse_dd_mm(raw)
    if dd is None or mm is None:
        return ""
    return f"{dd:02d}/{mm:02d}"


def _to_input_date(raw: str | None) -> str:
    dd, mm = _parse_dd_mm(raw)
    if dd is None or mm is None:
        return ""
    try:
        d = date(date.today().year, mm, dd)
        return d.isoformat()
    except ValueError:
        return ""


def _days_until_next(raw: str | None, today: date) -> int | None:
    dd, mm = _parse_dd_mm(raw)
    if dd is None or mm is None:
        return None

    try:
        this_year = date(today.year, mm, dd)
    except ValueError:
        return None

    if this_year < today:
        try:
            next_d = date(today.year + 1, mm, dd)
        except ValueError:
            return None
    else:
        next_d = this_year

    return (next_d - today).days


# -----------------------------
# Filtering / searching / sorting
# -----------------------------


def _filter_and_sort_rows(
    rows: List[Dict[str, Any]],
    month_filter: int | None,
    search_q: str | None,
) -> List[Tuple[int, Dict[str, Any]]]:
    """
    Returns [(original_index, row), ...] filtered and sorted by:
      1) Anniversary calendar order (month/day)
      2) Couple name (last/first)
    Only includes rows with a valid anniversary.
    """
    q = (search_q or "").strip().lower()

    out: List[Tuple[int, Dict[str, Any]]] = []
    for idx, r in enumerate(rows):
        a_raw = _directory_row_anniversary_raw(r)
        dd, mm = _parse_dd_mm(a_raw)

        if dd is None or mm is None:
            continue

        if month_filter is not None and mm != month_filter:
            continue

        if q:
            hay = " ".join(
                [
                    _normalize_name(r.get("first_name")),
                    _normalize_name(r.get("last_name")),
                    _spouse_first(r),
                    _spouse_last(r),
                    _couple_display(r),
                    _normalize_name(r.get("department")),
                    _normalize_name(r.get("phone")),
                    _normalize_name(r.get("email")),
                    _format_for_display(a_raw),
                ]
            ).lower()
            if q not in hay:
                continue

        out.append((idx, r))

    def sort_key(item: Tuple[int, Dict[str, Any]]):
        _, row = item
        a = _directory_row_anniversary_raw(row)
        mmdd = _sort_key(a)

        ln = _normalize_name(row.get("last_name")).lower()
        fn = _normalize_name(row.get("first_name")).lower()
        sln = _spouse_last(row).lower()
        sfn = _spouse_first(row).lower()

        return (mmdd[0], mmdd[1], ln, fn, sln, sfn)

    return sorted(out, key=sort_key)


# -----------------------------
# Routes
# -----------------------------


@anniversaries_bp.route("/anniversaries")
@login_required
def anniversaries_root() -> str:
    return redirect(url_for("anniversaries.anniversaries_summary"))


@anniversaries_bp.route("/anniversaries/summary")
@login_required
def anniversaries_summary() -> str:
    nav_html = build_nav(active="anniversaries")

    rows = _load_directory()
    today = date.today()
    current_month = today.month

    month_param = (request.args.get("month") or "").strip()
    month_filter: int | None = None
    if month_param.isdigit():
        m = int(month_param)
        if 1 <= m <= 12:
            month_filter = m

    search_q_raw = (request.args.get("q") or "").strip()

    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        page = 1
    page = max(1, page)

    try:
        per_page = int(request.args.get("per_page", "50"))
    except ValueError:
        per_page = 50
    per_page = max(10, min(per_page, 200))

    role = _current_role()
    user_dept = _current_department()
    can_edit = _can_edit_directory()
    mask_minister = _mask_phone_email_for_minister()

    filtered_indexed_rows = _filter_and_sort_rows(rows, month_filter, search_q_raw)

    if role == "hod" and user_dept:
        filtered_indexed_rows = [
            (idx, r)
            for idx, r in filtered_indexed_rows
            if _normalize_name(r.get("department")).lower() == user_dept
        ]

    total_items = len(filtered_indexed_rows)
    total_pages = max(1, (total_items + per_page - 1) // per_page)
    if page > total_pages:
        page = total_pages

    start = (page - 1) * per_page
    end = start + per_page
    page_rows = filtered_indexed_rows[start:end]

    table_rows_html_parts: List[str] = []
    for idx, r in page_rows:
        couple = _couple_display(r)
        phone = _normalize_name(r.get("phone"))
        email = _normalize_name(r.get("email"))
        department = _normalize_name(r.get("department"))

        a_raw = _directory_row_anniversary_raw(r)
        anniv_display = _format_for_display(a_raw)

        phone_display = phone
        email_display = email
        if mask_minister and role == "minister":
            phone_display = "Hidden"
            email_display = "Hidden"

        if can_edit:
            actions_html = (
                f'<a href="/anniversaries/view/{idx}">View</a> · '
                f'<a href="/anniversaries/edit/{idx}">Edit</a> · '
                f'<a href="/anniversaries/delete/{idx}" '
                f'onclick="return confirm(\'Delete this entry?\')">Delete</a>'
            )
        else:
            actions_html = '<span class="muted">View only</span>'

        table_rows_html_parts.append(
            f"""
            <tr>
              <td>{escape(couple)}</td>
              <td>{escape(department)}</td>
              <td>{escape(anniv_display)}</td>
              <td>{escape(phone_display)}</td>
              <td>{escape(email_display)}</td>
              <td class="actions-cell">{actions_html}</td>
            </tr>
            """
        )

    if not table_rows_html_parts:
        table_rows_html = """
        <tr>
          <td colspan="6" class="empty-row">
            No anniversary entries match this filter.
          </td>
        </tr>
        """
    else:
        table_rows_html = "\n".join(table_rows_html_parts)

    upcoming: List[Dict[str, Any]] = []
    for r in rows:
        a_raw = _directory_row_anniversary_raw(r)
        days = _days_until_next(a_raw, today)
        if days is None:
            continue
        if 0 <= days <= 30:
            upcoming.append(
                {
                    "couple": _couple_display(r),
                    "anniv_raw": a_raw,
                    "days": days,
                }
            )

    upcoming_sorted = sorted(upcoming, key=lambda x: x["days"])
    upcoming_html_parts: List[str] = []

    if not upcoming_sorted:
        upcoming_html_parts.append('<li class="muted">No anniversaries in the next 30 days.</li>')
    else:
        for u in upcoming_sorted[:8]:
            label = _format_for_display(u["anniv_raw"])
            days = u["days"]
            name = u["couple"]

            if days == 0:
                days_text = "Today 🎉"
            elif days == 1:
                days_text = "In 1 day"
            else:
                days_text = f"In {days} days"

            upcoming_html_parts.append(
                f"<li><strong>{escape(name)}</strong> — {escape(label)} "
                f"<span class='muted'>({escape(days_text)})</span></li>"
            )

    upcoming_html = "\n".join(upcoming_html_parts)

    month_options: List[str] = ['<option value="">All</option>']
    for i, name in enumerate(MONTH_NAMES, start=1):
        selected = " selected" if month_filter == i else ""
        month_options.append(f'<option value="{i}"{selected}>{i:02d} – {escape(name)}</option>')
    month_options_html = "\n          ".join(month_options)

    if month_filter:
        month_label = f"{month_filter:02d} – {MONTH_NAMES[month_filter - 1]}"
    else:
        month_label = "all months"

    def _page_url(p: int) -> str:
        return url_for(
            "anniversaries.anniversaries_summary",
            page=p,
            per_page=per_page,
            month=month_filter or "",
            q=search_q_raw or "",
        )

    pagination_html_parts: List[str] = [f'<span class="muted">Page {page} of {total_pages}</span>']
    if page > 1:
        pagination_html_parts.append(f'<a href="{_page_url(page - 1)}" class="btn btn-small">Previous</a>')
    if page < total_pages:
        pagination_html_parts.append(f'<a href="{_page_url(page + 1)}" class="btn btn-small">Next</a>')
    pagination_html = " &nbsp; ".join(pagination_html_parts)

    search_q_html = escape(search_q_raw)
    month_label_html = escape(month_label)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Wedding Anniversaries</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
  <style>
    .anniv-layout {{ margin-top: 1.0rem; }}
    .anniv-toolbar {{
      display: flex; align-items: center; justify-content: space-between;
      gap: 1rem; margin: 1rem 0 0.75rem 0; font-size: 0.85rem; flex-wrap: wrap;
    }}
    .anniv-filters {{
      display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; margin: 0;
    }}
    .anniv-filters label {{ font-size: 0.8rem; color: #6b7280; }}
    .anniv-filters select,
    .anniv-filters input[type="text"] {{
      padding: 4px 8px; font-size: 0.8rem; border-radius: 6px;
      border: 1px solid rgba(148, 163, 184, 0.8); background: #f9fafb;
    }}
    body.dark-mode .anniv-filters select,
    body.dark-mode .anniv-filters input[type="text"] {{
      background: #020617; border-color: rgba(51, 65, 85, 0.9); color: #e5e7eb;
    }}
    .anniv-table-wrapper {{ margin-top: 0.25rem; }}
    .anniv-table {{ width: 100%; border-collapse: collapse; font-size: 0.8rem; }}
    .anniv-table th, .anniv-table td {{
      padding: 6px 10px; border-bottom: 1px solid rgba(148, 163, 184, 0.35);
      vertical-align: middle; white-space: nowrap;
    }}
    .anniv-table th {{
      text-align: left; font-weight: 600; font-size: 0.7rem;
      text-transform: uppercase; letter-spacing: 0.04em; color: #6b7280;
    }}
    body.dark-mode .anniv-table th, body.dark-mode .anniv-table td {{
      border-bottom-color: rgba(51, 65, 85, 0.9);
    }}
    .pagination-bar {{
      margin-top: 0.75rem; display: flex; gap: 0.75rem;
      align-items: center; justify-content: flex-end; font-size: 0.8rem;
    }}
    .actions-cell {{ text-align: right; font-size: 0.75rem; }}
  </style>
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}

  <div class="page-container anniv-layout">
    <section class="page-section">
      <h1>Wedding Anniversaries</h1>
      <p class="subtitle">Couples with recorded wedding anniversaries, sorted by date (month/day).</p>

      <div class="summary-cards summary-cards-2">
        <div class="summary-card">
          <h3>Upcoming anniversaries (next 30 days)</h3>
          <ul class="landing-list">
            {upcoming_html}
          </ul>
          <p class="muted">
            Anniversaries are stored as <strong>day + month only</strong>, no year.
          </p>
        </div>

        <div class="summary-card">
          <h3>Actions</h3>
          <ul class="landing-list">
            <li><a href="/anniversaries/new">Add new anniversary entry</a></li>
            <li><a href="/anniversaries/upcoming">Open full upcoming anniversaries view</a></li>
            <li><a href="/anniversaries/export/anniversaries">Download anniversaries as CSV</a></li>
            <li><a href="/anniversaries/whatsapp/month/{current_month}">Copy WhatsApp anniversaries text for this month</a></li>
            <li><a href="/anniversaries/export/full?month={month_filter or ""}&q={search_q_html}">Download CURRENT view as CSV</a></li>
            <li><a href="/anniversaries/import">Import anniversaries from CSV</a></li>
          </ul>
          <p class="muted">
            Use CSV for announcements or records, and WhatsApp text for quick broadcasts.
          </p>
        </div>
      </div>

      <div class="anniv-toolbar">
        <form method="get" action="/anniversaries/summary" class="anniv-filters">
          <label for="month-filter">Filter by anniversary month:</label>
          <select id="month-filter" name="month">
            {month_options_html}
          </select>

          <label for="search-q">Search:</label>
          <input
            type="text"
            id="search-q"
            name="q"
            placeholder="Couple, phone, email, department"
            value="{search_q_html}"
          />
          <button type="submit" class="btn btn-small">Apply</button>
        </form>

        <span class="muted">
          Showing anniversaries for {month_label_html}. Sorted by 💍 anniversary (month/day).
        </span>
      </div>

      <div class="entries-table-wrapper anniv-table-wrapper">
        <table class="entries-table anniv-table">
          <thead>
            <tr>
              <th>Couple</th>
              <th>Department</th>
              <th>Anniversary</th>
              <th>Phone</th>
              <th>Email</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {table_rows_html}
          </tbody>
        </table>
      </div>

      <div class="pagination-bar">
        {pagination_html}
      </div>
    </section>
  </div>
</body>
</html>
"""
    return _finalize_html(html)


@anniversaries_bp.route("/anniversaries/new", methods=["GET", "POST"])
@login_required
def anniversaries_new() -> str:
    if not _can_edit_directory():
        abort(403)

    nav_html = build_nav(active="anniversaries")

    if request.method == "POST":
        rows = _load_directory()

        first_name = _normalize_name(request.form.get("first_name"))
        last_name = _normalize_name(request.form.get("last_name"))
        spouse_first_name = _normalize_name(request.form.get("spouse_first_name"))
        spouse_last_name = _normalize_name(request.form.get("spouse_last_name"))

        phone = _normalize_name(request.form.get("phone"))
        email = _normalize_name(request.form.get("email"))
        department = _normalize_name(request.form.get("department"))
        anniv_raw = (request.form.get("anniversary") or "").strip()
        anniv_dd_mm = _to_dd_mm(anniv_raw)

        rows.append(
            {
                "first_name": first_name,
                "last_name": last_name,
                "spouse_first_name": spouse_first_name,
                "spouse_last_name": spouse_last_name,
                "phone": phone,
                "email": email,
                "department": department,
                "wedding_anniversary": anniv_dd_mm,
                "created_at": datetime.utcnow().isoformat(timespec="seconds"),
            }
        )
        _save_directory(rows)
        return redirect(url_for("anniversaries.anniversaries_summary"))

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Add anniversary entry</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}

  <div class="page-container">
    <section class="page-section">
      <h1>Add wedding anniversary</h1>
      <p class="subtitle">Couple details and wedding anniversary date.</p>

      <form method="post" class="form-card">
        <div class="form-row">
          <label for="first_name">Spouse 1 first name</label>
          <input type="text" id="first_name" name="first_name" required />
        </div>

        <div class="form-row">
          <label for="last_name">Spouse 1 last name</label>
          <input type="text" id="last_name" name="last_name" required />
        </div>

        <div class="form-row">
          <label for="spouse_first_name">Spouse 2 first name</label>
          <input type="text" id="spouse_first_name" name="spouse_first_name" required />
        </div>

        <div class="form-row">
          <label for="spouse_last_name">Spouse 2 last name</label>
          <input type="text" id="spouse_last_name" name="spouse_last_name" />
          <p class="page-footnote">Leave empty if the same as spouse 1 last name.</p>
        </div>

        <div class="form-row">
          <label for="department">Department / Group</label>
          <input type="text" id="department" name="department" />
        </div>

        <div class="form-row">
          <label for="phone">Phone</label>
          <input type="text" id="phone" name="phone" />
        </div>

        <div class="form-row">
          <label for="email">Email</label>
          <input type="text" id="email" name="email" />
        </div>

        <div class="form-row">
          <label for="anniversary">Wedding Anniversary</label>
          <input type="date" id="anniversary" name="anniversary" />
          <p class="page-footnote">
            Year is ignored internally – we only store day and month (DD-MM).
          </p>
        </div>

        <div class="form-actions">
          <button type="submit" class="btn btn-primary">Save</button>
          <a href="/anniversaries/summary" class="btn">Cancel</a>
        </div>
      </form>
    </section>
  </div>
</body>
</html>
"""
    return _finalize_html(html)


@anniversaries_bp.route("/anniversaries/view/<int:idx>")
@login_required
def anniversaries_view(idx: int) -> str:
    nav_html = build_nav(active="anniversaries")
    rows = _load_directory()
    if idx < 0 or idx >= len(rows):
        return redirect(url_for("anniversaries.anniversaries_summary"))

    r = rows[idx]

    role = _current_role()
    mask_minister = _mask_phone_email_for_minister()
    can_edit = _can_edit_directory()

    first_name = _normalize_name(r.get("first_name"))
    last_name = _normalize_name(r.get("last_name"))
    spouse_first_name = _spouse_first(r)
    spouse_last_name = _spouse_last(r)
    couple = _couple_display(r)

    department = _normalize_name(r.get("department"))
    anniv_display = _format_for_display(_directory_row_anniversary_raw(r))

    phone = _normalize_name(r.get("phone"))
    email = _normalize_name(r.get("email"))
    if mask_minister and role == "minister":
        phone = "Hidden"
        email = "Hidden"

    edit_btn = ""
    if can_edit:
        edit_btn = f'<a href="/anniversaries/edit/{idx}" class="btn btn-primary">Edit</a>'

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>View anniversary entry</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}

  <div class="page-container">
    <section class="page-section">
      <h1>Anniversary entry</h1>
      <p class="subtitle">Read-only details for this couple.</p>

      <div class="form-card">
        <div class="form-row"><strong>Couple:</strong> {escape(couple)}</div>
        <div class="form-row"><strong>Spouse 1:</strong> {escape(first_name)} {escape(last_name)}</div>
        <div class="form-row"><strong>Spouse 2:</strong> {escape(spouse_first_name)} {escape(spouse_last_name)}</div>
        <div class="form-row"><strong>Department:</strong> {escape(department)}</div>
        <div class="form-row"><strong>Anniversary:</strong> {escape(anniv_display)}</div>
        <div class="form-row"><strong>Phone:</strong> {escape(phone)}</div>
        <div class="form-row"><strong>Email:</strong> {escape(email)}</div>
      </div>

      <div class="form-actions">
        {edit_btn}
        <a href="/anniversaries/summary" class="btn">Back to anniversaries</a>
      </div>
    </section>
  </div>
</body>
</html>
"""
    return _finalize_html(html)


@anniversaries_bp.route("/anniversaries/edit/<int:idx>", methods=["GET", "POST"])
@login_required
def anniversaries_edit(idx: int) -> str:
    if not _can_edit_directory():
        abort(403)

    nav_html = build_nav(active="anniversaries")
    rows = _load_directory()
    if idx < 0 or idx >= len(rows):
        return redirect(url_for("anniversaries.anniversaries_summary"))

    if request.method == "POST":
        first_name = _normalize_name(request.form.get("first_name"))
        last_name = _normalize_name(request.form.get("last_name"))
        spouse_first_name = _normalize_name(request.form.get("spouse_first_name"))
        spouse_last_name = _normalize_name(request.form.get("spouse_last_name"))

        phone = _normalize_name(request.form.get("phone"))
        email = _normalize_name(request.form.get("email"))
        department = _normalize_name(request.form.get("department"))
        anniv_raw = (request.form.get("anniversary") or "").strip()
        anniv_dd_mm = _to_dd_mm(anniv_raw)

        rows[idx].update(
            {
                "first_name": first_name,
                "last_name": last_name,
                "spouse_first_name": spouse_first_name,
                "spouse_last_name": spouse_last_name,
                "phone": phone,
                "email": email,
                "department": department,
                "wedding_anniversary": anniv_dd_mm,
            }
        )
        _save_directory(rows)
        return redirect(url_for("anniversaries.anniversaries_summary"))

    r = rows[idx]
    first_name = _normalize_name(r.get("first_name"))
    last_name = _normalize_name(r.get("last_name"))
    spouse_first_name = _spouse_first(r)
    spouse_last_name = _spouse_last(r)

    phone = _normalize_name(r.get("phone"))
    email = _normalize_name(r.get("email"))
    department = _normalize_name(r.get("department"))
    anniv_input = _to_input_date(_directory_row_anniversary_raw(r))

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Edit anniversary entry</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}

  <div class="page-container">
    <section class="page-section">
      <h1>Edit wedding anniversary</h1>
      <p class="subtitle">Update couple details and anniversary information.</p>

      <form method="post" class="form-card">
        <div class="form-row">
          <label for="first_name">Spouse 1 first name</label>
          <input type="text" id="first_name" name="first_name" value="{escape(first_name)}" required />
        </div>

        <div class="form-row">
          <label for="last_name">Spouse 1 last name</label>
          <input type="text" id="last_name" name="last_name" value="{escape(last_name)}" required />
        </div>

        <div class="form-row">
          <label for="spouse_first_name">Spouse 2 first name</label>
          <input type="text" id="spouse_first_name" name="spouse_first_name" value="{escape(spouse_first_name)}" required />
        </div>

        <div class="form-row">
          <label for="spouse_last_name">Spouse 2 last name</label>
          <input type="text" id="spouse_last_name" name="spouse_last_name" value="{escape(spouse_last_name)}" />
          <p class="page-footnote">Leave empty if the same as spouse 1 last name.</p>
        </div>

        <div class="form-row">
          <label for="department">Department / Group</label>
          <input type="text" id="department" name="department" value="{escape(department)}" />
        </div>

        <div class="form-row">
          <label for="phone">Phone</label>
          <input type="text" id="phone" name="phone" value="{escape(phone)}" />
        </div>

        <div class="form-row">
          <label for="email">Email</label>
          <input type="text" id="email" name="email" value="{escape(email)}" />
        </div>

        <div class="form-row">
          <label for="anniversary">Wedding Anniversary</label>
          <input type="date" id="anniversary" name="anniversary" value="{escape(anniv_input)}" />
          <p class="page-footnote">Year is ignored internally – we only store day and month (DD-MM).</p>
        </div>

        <div class="form-actions">
          <button type="submit" class="btn btn-primary">Save changes</button>
          <a href="/anniversaries/summary" class="btn">Cancel</a>
        </div>
      </form>
    </section>
  </div>
</body>
</html>
"""
    return _finalize_html(html)


@anniversaries_bp.route("/anniversaries/delete/<int:idx>")
@login_required
def anniversaries_delete(idx: int):
    if not _can_edit_directory():
        abort(403)

    rows = _load_directory()
    if 0 <= idx < len(rows):
        rows.pop(idx)
        _save_directory(rows)

    return redirect(url_for("anniversaries.anniversaries_summary"))


@anniversaries_bp.route("/anniversaries/upcoming")
@login_required
def anniversaries_upcoming() -> str:
    nav_html = build_nav(active="anniversaries")

    rows = _load_directory()
    today = date.today()

    role = _current_role()
    mask_minister = _mask_phone_email_for_minister()

    upcoming: List[Dict[str, Any]] = []
    for r in rows:
        a_raw = _directory_row_anniversary_raw(r)
        days = _days_until_next(a_raw, today)
        if days is None:
            continue
        if 0 <= days <= 30:
            phone = _normalize_name(r.get("phone"))
            email = _normalize_name(r.get("email"))
            if mask_minister and role == "minister":
                phone = "Hidden"
                email = "Hidden"

            upcoming.append(
                {
                    "couple": _couple_display(r),
                    "department": _normalize_name(r.get("department")),
                    "phone": phone,
                    "email": email,
                    "anniversary": a_raw,
                    "days": days,
                }
            )

    upcoming_sorted = sorted(upcoming, key=lambda x: x["days"])

    rows_html_parts: List[str] = []
    for u in upcoming_sorted:
        anniv_display = _format_for_display(u["anniversary"])
        days = u["days"]
        if days == 0:
            days_text = "Today 🎉"
        elif days == 1:
            days_text = "In 1 day"
        else:
            days_text = f"In {days} days"

        rows_html_parts.append(
            f"""
            <tr>
              <td>{escape(u["couple"])}</td>
              <td>{escape(u["department"])}</td>
              <td>{escape(anniv_display)}</td>
              <td>{escape(days_text)}</td>
              <td>{escape(u["phone"])}</td>
              <td>{escape(u["email"])}</td>
            </tr>
            """
        )

    if not rows_html_parts:
        rows_html = """
        <tr>
          <td colspan="6" class="empty-row">No anniversaries in the next 30 days.</td>
        </tr>
        """
    else:
        rows_html = "\n".join(rows_html_parts)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Upcoming anniversaries</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}

  <div class="page-container">
    <section class="page-section">
      <h1>Upcoming anniversaries</h1>
      <p class="subtitle">Anniversaries happening in the next 30 days, sorted by how soon they are.</p>

      <div class="entries-table-wrapper summary-table">
        <table class="entries-table summary-table">
          <thead>
            <tr>
              <th>Couple</th>
              <th>Department</th>
              <th>Anniversary</th>
              <th>When</th>
              <th>Phone</th>
              <th>Email</th>
            </tr>
          </thead>
          <tbody>
            {rows_html}
          </tbody>
        </table>
      </div>

      <div class="landing-actions">
        <a href="/anniversaries/summary" class="btn">Back to anniversaries</a>
      </div>
    </section>
  </div>
</body>
</html>
"""
    return _finalize_html(html)


@anniversaries_bp.route("/anniversaries/export/anniversaries")
@login_required
def anniversaries_export_all():
    rows = _load_directory()

    only = []
    for r in rows:
        a_raw = _directory_row_anniversary_raw(r)
        dd, mm = _parse_dd_mm(a_raw)
        if dd is None or mm is None:
            continue
        only.append(r)

    rows_sorted = sorted(only, key=lambda r: _sort_key(_directory_row_anniversary_raw(r)))

    lines: List[str] = ["Couple,Department,Anniversary,Phone,Email"]
    for r in rows_sorted:
        couple = _couple_display(r)
        dept = _normalize_name(r.get("department"))
        phone = _normalize_name(r.get("phone"))
        email = _normalize_name(r.get("email"))
        anniv = _format_for_display(_directory_row_anniversary_raw(r))
        lines.append(f"{couple},{dept},{anniv},{phone},{email}")

    resp = make_response("\n".join(lines))
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=anniversaries.csv"
    return resp


@anniversaries_bp.route("/anniversaries/export/full")
@login_required
def anniversaries_export_full():
    rows = _load_directory()

    month_param = (request.args.get("month") or "").strip()
    month_filter: int | None = None
    if month_param.isdigit():
        m = int(month_param)
        if 1 <= m <= 12:
            month_filter = m

    search_q_raw = (request.args.get("q") or "").strip()

    filtered_indexed_rows = _filter_and_sort_rows(rows, month_filter, search_q_raw)
    filtered_rows = [r for _, r in filtered_indexed_rows]

    lines: List[str] = ["Couple,Department,Anniversary,Phone,Email"]
    for r in filtered_rows:
        couple = _couple_display(r)
        dept = _normalize_name(r.get("department"))
        phone = _normalize_name(r.get("phone"))
        email = _normalize_name(r.get("email"))
        anniv = _format_for_display(_directory_row_anniversary_raw(r))
        lines.append(f"{couple},{dept},{anniv},{phone},{email}")

    resp = make_response("\n".join(lines))
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=anniversaries_full.csv"
    return resp


@anniversaries_bp.route("/anniversaries/import", methods=["GET", "POST"])
@login_required
def anniversaries_import() -> str:
    """
    CSV import for anniversaries.
    Expected header (case-insensitive):
      first_name,last_name,spouse_first_name,spouse_last_name,department,anniversary,phone,email
    Anniversary can be DD-MM, DD/MM, or YYYY-MM-DD.
    Saves into directory_data.json with key 'wedding_anniversary' as DD-MM.
    """
    if not _can_edit_directory():
        abort(403)

    nav_html = build_nav(active="anniversaries")

    if request.method == "POST":
        file = request.files.get("file")
        mode = (request.form.get("mode") or "append").lower()

        if not file or file.filename == "":
            msg = "No file selected."
        else:
            try:
                content = file.read().decode("utf-8", errors="ignore")
                reader = csv.DictReader(content.splitlines())

                new_rows: List[Dict[str, Any]] = []
                for row in reader:
                    fn = _normalize_name(row.get("first_name"))
                    ln = _normalize_name(row.get("last_name"))
                    sfn = _normalize_name(row.get("spouse_first_name"))
                    sln = _normalize_name(row.get("spouse_last_name"))
                    dept = _normalize_name(row.get("department"))
                    phone = _normalize_name(row.get("phone"))
                    email = _normalize_name(row.get("email"))
                    anniv_raw = _normalize_name(row.get("anniversary"))
                    anniv_dd_mm = _to_dd_mm(anniv_raw)

                    if (not fn and not ln) or not sfn:
                        continue
                    if not anniv_dd_mm:
                        continue

                    new_rows.append(
                        {
                            "first_name": fn,
                            "last_name": ln,
                            "spouse_first_name": sfn,
                            "spouse_last_name": sln,
                            "department": dept,
                            "phone": phone,
                            "email": email,
                            "wedding_anniversary": anniv_dd_mm,
                            "created_at": datetime.utcnow().isoformat(timespec="seconds"),
                        }
                    )

                existing = _load_directory()
                merged = new_rows if mode == "replace" else (existing + new_rows)
                _save_directory(merged)
                msg = f"Imported {len(new_rows)} entries successfully."
            except Exception as e:
                msg = f"Import failed: {e!r}"

        html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Import anniversaries CSV</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}
  <div class="page-container">
    <section class="page-section">
      <h1>Import anniversaries (CSV)</h1>
      <p class="subtitle">{escape(msg)}</p>
      <div class="landing-actions">
        <a href="/anniversaries/summary" class="btn">Back to anniversaries</a>
      </div>
    </section>
  </div>
</body>
</html>
"""
        return _finalize_html(html)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Import anniversaries CSV</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}
  <div class="page-container">
    <section class="page-section">
      <h1>Import anniversaries from CSV</h1>
      <p class="subtitle">
        Upload CSV with columns:
        <code>first_name,last_name,spouse_first_name,spouse_last_name,department,anniversary,phone,email</code>.
      </p>

      <form method="post" enctype="multipart/form-data" class="form-card">
        <div class="form-row">
          <label for="file">CSV file</label>
          <input type="file" id="file" name="file" accept=".csv" required />
        </div>

        <div class="form-row">
          <label for="mode">Import mode</label>
          <select id="mode" name="mode">
            <option value="append">Append to existing directory</option>
            <option value="replace">Replace existing directory</option>
          </select>
        </div>

        <div class="form-actions">
          <button type="submit" class="btn btn-primary">Import</button>
          <a href="/anniversaries/summary" class="btn">Cancel</a>
        </div>
      </form>
    </section>
  </div>
</body>
</html>
"""
    return _finalize_html(html)


@anniversaries_bp.route(
    "/anniversaries/whatsapp/month/<int:month>",
    endpoint="anniversaries_whatsapp_month_view",
)
@login_required
def anniversaries_whatsapp_month(month: int) -> str:
    nav_html = build_nav(active="anniversaries")

    if month < 1 or month > 12:
        return redirect(url_for("anniversaries.anniversaries_summary"))

    rows = _load_directory()

    filtered_indexed = _filter_and_sort_rows(rows, month, search_q=None)
    filtered_rows = [r for _, r in filtered_indexed]

    month_name = MONTH_NAMES[month - 1]

    lines: List[str] = []
    lines.append(f"*💍 {month_name} Wedding Anniversaries*")
    lines.append("")

    if not filtered_rows:
        lines.append("No anniversaries recorded for this month.")
    else:
        for r in filtered_rows:
            name = _couple_display(r)
            a = _directory_row_anniversary_raw(r)
            a_disp = _format_for_display(a)
            if not name:
                continue
            lines.append(f"• {name} — {a_disp}")

    lines.append("")
    lines.append("*Happy anniversary in advance!* 💐")

    message = "\n".join(lines)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>WhatsApp Anniversaries - {escape(month_name)}</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">☰</button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}

  <div class="page-container">
    <section class="page-section">
      <h1>WhatsApp anniversaries text</h1>
      <p class="subtitle">
        Copy and paste into WhatsApp broadcast for <strong>{escape(month_name)}</strong>.
      </p>

      <div class="form-card">
        <div class="form-row">
          <label for="wa_text">Message</label>
          <textarea id="wa_text" rows="14" style="width:100%; resize:vertical;">{escape(message)}</textarea>
        </div>

        <div class="form-actions">
          <button type="button" class="btn btn-primary" onclick="copyWaText()">Copy to clipboard</button>
          <a class="btn" href="/anniversaries/summary?month={month}">Back to anniversaries (filtered)</a>
        </div>

        <p class="muted" id="copy_status" style="margin-top:0.75rem;"></p>
      </div>
    </section>
  </div>

  <script>
    function copyWaText() {{
      const el = document.getElementById("wa_text");
      el.focus();
      el.select();
      try {{
        const ok = document.execCommand("copy");
        document.getElementById("copy_status").textContent = ok ? "Copied ✅" : "Copy failed (select and copy manually).";
      }} catch (e) {{
        document.getElementById("copy_status").textContent = "Copy failed (select and copy manually).";
      }}
      window.getSelection().removeAllRanges();
    }}
  </script>
</body>
</html>
"""
    return _finalize_html(html)
