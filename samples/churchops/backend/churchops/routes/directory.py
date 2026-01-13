# backend/churchops/routes/directory.py

from __future__ import annotations

import csv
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

directory_bp = Blueprint("directory", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]

# Legacy (global) fallback – keep the constant, but DO NOT prefer
DIRECTORY_FILE = BASE_DIR / "directory_data.json"

# Canonical tenant filename
TENANT_DIRECTORY_FILE = "directory_data.json"


# -----------------------------
# Tenant-scoped storage (same pattern as your other routes)
# -----------------------------
def _tenant_slug() -> str:
    """
    Use a *slug* folder name under instance/tenants/<slug>/...
    Prefer g.tenant_slug when available. Fall back to g.tenant_id only if it is already a slug.
    Otherwise fall back to session tenant slug if present, else "demo".
    """
    try:
        slug = getattr(g, "tenant_slug", None)
        if slug:
            s = str(slug).strip().lower()
            return s or "demo"
    except Exception:
        pass

    # g.tenant_id may be numeric in some setups; only accept it if it looks like a slug.
    try:
        tid = getattr(g, "tenant_id", None)
        if tid is not None:
            s = str(tid).strip().lower()
            if s and not s.isdigit():
                return s
    except Exception:
        pass

    # session fallback
    try:
        st = session.get("tenant_id") or session.get("tenant_slug")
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
    # Only Admin and Pastor can create/edit/delete/import
    role = _current_role()
    return role in {"admin", "pastor"}


def _mask_phone_email_for_minister() -> bool:
    # Ministers can see names & departments but not phone/email
    return _current_role() == "minister"


# -----------------------------
# Helpers: load / save JSON (TENANT-SCOPED)
# -----------------------------
def _load_directory() -> List[Dict[str, Any]]:
    path = _tenant_file(TENANT_DIRECTORY_FILE)
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_directory(rows: List[Dict[str, Any]]) -> None:
    path = _tenant_file(TENANT_DIRECTORY_FILE)
    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _normalize_name(value: str | None) -> str:
    return (value or "").strip()


# -----------------------------
# Birthday parsing / handling
# -----------------------------
def _directory_row_birthday_raw(row: Dict[str, Any]) -> str:
    """
    Get a birthday string from a directory row.

    Supports:
      - row['birthday'] as string (DD-MM, DD/MM, YYYY-MM-DD, ISO etc)
      - or row['birth_day'] + row['birth_month'] as ints/strings
    """
    b = row.get("birthday")
    if isinstance(b, str):
        s = b.strip()
        if s:
            return s

    day = row.get("birth_day")
    month = row.get("birth_month")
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


# Compatibility alias (your directory_months.py referenced this name)
_row_birthday_raw = _directory_row_birthday_raw


def _parse_birthday_dd_mm(birthday_raw: str | None) -> tuple[int | None, int | None]:
    """
    Parse birthday string into (dd, mm).

    Accepts:
      - DD-MM
      - DD/MM
      - YYYY-MM-DD
      - YYYY/MM/DD
      - YYYY-MM-DDTHH:MM:SS (date part only)
    """
    if not birthday_raw:
        return (None, None)

    s = birthday_raw.strip()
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
            # If first part is year => YYYY-MM-DD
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


def _to_dd_mm(birthday_raw: str | None) -> str:
    """
    Convert from HTML <input type="date"> value (YYYY-MM-DD)
    to internal DD-MM. Also normalises DD/MM etc.
    """
    if not birthday_raw:
        return ""
    s = birthday_raw.strip()
    if not s:
        return ""
    dd, mm = _parse_birthday_dd_mm(s)
    if dd is not None and mm is not None:
        return f"{dd:02d}-{mm:02d}"
    return s


def _birthday_sort_key(birthday_raw: str | None) -> tuple[int, int]:
    """
    Sort by calendar order: (MM, DD). Invalid go to bottom.
    """
    dd, mm = _parse_birthday_dd_mm(birthday_raw)
    if dd is None or mm is None:
        return (99, 99)
    return (mm, dd)


def _format_birthday_for_display(birthday_raw: str | None) -> str:
    """
    Normalise any accepted birthday value to 'DD/MM' for display.
    """
    dd, mm = _parse_birthday_dd_mm(birthday_raw)
    if dd is None or mm is None:
        return ""
    return f"{dd:02d}/{mm:02d}"


def _birthday_to_input_date(birthday_raw: str | None) -> str:
    """
    Turn 'DD-MM' into YYYY-MM-DD for <input type="date">.
    Uses current year (year is ignored in storage).
    """
    dd, mm = _parse_birthday_dd_mm(birthday_raw)
    if dd is None or mm is None:
        return ""
    try:
        d = date(date.today().year, mm, dd)
        return d.isoformat()
    except ValueError:
        return ""


def _days_until_next_birthday(birthday_raw: str | None, today: date) -> int | None:
    dd, mm = _parse_birthday_dd_mm(birthday_raw)
    if dd is None or mm is None:
        return None

    try:
        this_year = date(today.year, mm, dd)
    except ValueError:
        return None

    if this_year < today:
        try:
            next_bday = date(today.year + 1, mm, dd)
        except ValueError:
            return None
    else:
        next_bday = this_year

    return (next_bday - today).days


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
      1) Birthday calendar order (month/day)
      2) Last name
      3) First name
    """
    q = (search_q or "").strip().lower()

    out: List[Tuple[int, Dict[str, Any]]] = []
    for idx, r in enumerate(rows):
        b_raw = _directory_row_birthday_raw(r)
        dd, mm = _parse_birthday_dd_mm(b_raw)

        # Month filter
        if month_filter is not None:
            if mm != month_filter:
                continue

        # Search filter
        if q:
            hay = " ".join(
                [
                    _normalize_name(r.get("first_name")),
                    _normalize_name(r.get("last_name")),
                    _normalize_name(r.get("department")),
                    _normalize_name(r.get("phone")),
                    _normalize_name(r.get("email")),
                    _format_birthday_for_display(b_raw),
                ]
            ).lower()
            if q not in hay:
                continue

        out.append((idx, r))

    def sort_key(item: Tuple[int, Dict[str, Any]]):
        _, row = item
        b = _directory_row_birthday_raw(row)
        mmdd = _birthday_sort_key(b)
        ln = _normalize_name(row.get("last_name")).lower()
        fn = _normalize_name(row.get("first_name")).lower()
        return (mmdd[0], mmdd[1], ln, fn)

    return sorted(out, key=sort_key)


# -----------------------------
# Routes
# -----------------------------
@directory_bp.route("/directory")
@login_required
def directory_root() -> str:
    return redirect(url_for("directory.directory_summary"))


@directory_bp.route("/directory/summary")
@login_required
def directory_summary() -> str:
    nav_html = build_nav(active="directory")

    rows = _load_directory()
    today = date.today()
    current_month = today.month

    # ---- filters
    month_param = (request.args.get("month") or "").strip()
    month_filter: int | None = None
    if month_param.isdigit():
        m = int(month_param)
        if 1 <= m <= 12:
            month_filter = m

    search_q_raw = (request.args.get("q") or "").strip()

    # ---- pagination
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

    # ---- role rules
    role = _current_role()
    user_dept = _current_department()
    can_edit = _can_edit_directory()
    mask_minister = _mask_phone_email_for_minister()

    # ---- filter/sort
    filtered_indexed_rows = _filter_and_sort_rows(rows, month_filter, search_q_raw)

    # HOD: only own dept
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

    # ---- table rows
    table_rows_html_parts: List[str] = []
    for idx, r in page_rows:
        first_name = _normalize_name(r.get("first_name"))
        last_name = _normalize_name(r.get("last_name"))
        phone = _normalize_name(r.get("phone"))
        email = _normalize_name(r.get("email"))
        department = _normalize_name(r.get("department"))

        b_raw = _directory_row_birthday_raw(r)
        birthday_display = _format_birthday_for_display(b_raw)

        phone_display = phone
        email_display = email
        if mask_minister and role == "minister":
            phone_display = "Hidden"
            email_display = "Hidden"

        if can_edit:
            actions_html = (
                f'<a href="/directory/view/{idx}">View</a> · '
                f'<a href="/directory/edit/{idx}">Edit</a> · '
                f'<a href="/directory/delete/{idx}" '
                f'onclick="return confirm(\'Delete this entry?\')">Delete</a>'
            )
        else:
            actions_html = '<span class="muted">View only</span>'

        table_rows_html_parts.append(
            f"""
            <tr>
              <td>{escape(last_name)}</td>
              <td>{escape(first_name)}</td>
              <td>{escape(department)}</td>
              <td>{escape(birthday_display)}</td>
              <td>{escape(phone_display)}</td>
              <td>{escape(email_display)}</td>
              <td class="actions-cell">{actions_html}</td>
            </tr>
            """
        )

    if not table_rows_html_parts:
        table_rows_html = """
        <tr>
          <td colspan="7" class="empty-row">
            No directory entries match this filter.
          </td>
        </tr>
        """
    else:
        table_rows_html = "\n".join(table_rows_html_parts)

    # ---- upcoming birthdays (next 30 days)
    upcoming: List[Dict[str, Any]] = []
    for r in rows:
        b_raw = _directory_row_birthday_raw(r)
        days = _days_until_next_birthday(b_raw, today)
        if days is None:
            continue
        if 0 <= days <= 30:
            upcoming.append(
                {
                    "first_name": _normalize_name(r.get("first_name")),
                    "last_name": _normalize_name(r.get("last_name")),
                    "birthday_raw": b_raw,
                    "days": days,
                }
            )

    upcoming_sorted = sorted(upcoming, key=lambda x: x["days"])
    upcoming_html_parts: List[str] = []

    if not upcoming_sorted:
        upcoming_html_parts.append('<li class="muted">No birthdays in the next 30 days.</li>')
    else:
        for u in upcoming_sorted[:8]:
            label = _format_birthday_for_display(u["birthday_raw"])
            days = u["days"]
            name = f"{u['first_name']} {u['last_name']}".strip()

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

    # ---- month options
    month_options: List[str] = ['<option value="">All</option>']
    for i, name in enumerate(MONTH_NAMES, start=1):
        selected = " selected" if month_filter == i else ""
        month_options.append(f'<option value="{i}"{selected}>{i:02d} – {escape(name)}</option>')
    month_options_html = "\n          ".join(month_options)

    if month_filter:
        month_label = f"{month_filter:02d} – {MONTH_NAMES[month_filter - 1]}"
    else:
        month_label = "all months"

    # ---- pagination urls
    def _page_url(p: int) -> str:
        return url_for(
            "directory.directory_summary",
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

    # ---- final HTML
    search_q_html = escape(search_q_raw)
    month_label_html = escape(month_label)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Church Directory</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
  <style>
    .directory-layout {{ margin-top: 1.0rem; }}
    .directory-toolbar {{
      display: flex; align-items: center; justify-content: space-between;
      gap: 1rem; margin: 1rem 0 0.75rem 0; font-size: 0.85rem; flex-wrap: wrap;
    }}
    .directory-filters {{
      display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; margin: 0;
    }}
    .directory-filters label {{ font-size: 0.8rem; color: #6b7280; }}
    .directory-filters select,
    .directory-filters input[type="text"] {{
      padding: 4px 8px; font-size: 0.8rem; border-radius: 6px;
      border: 1px solid rgba(148, 163, 184, 0.8); background: #f9fafb;
    }}
    body.dark-mode .directory-filters select,
    body.dark-mode .directory-filters input[type="text"] {{
      background: #020617; border-color: rgba(51, 65, 85, 0.9); color: #e5e7eb;
    }}
    .directory-table-wrapper {{ margin-top: 0.25rem; }}
    .directory-table {{ width: 100%; border-collapse: collapse; font-size: 0.8rem; }}
    .directory-table th, .directory-table td {{
      padding: 6px 10px; border-bottom: 1px solid rgba(148, 163, 184, 0.35);
      vertical-align: middle; white-space: nowrap;
    }}
    .directory-table th {{
      text-align: left; font-weight: 600; font-size: 0.7rem;
      text-transform: uppercase; letter-spacing: 0.04em; color: #6b7280;
    }}
    body.dark-mode .directory-table th, body.dark-mode .directory-table td {{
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

  <div class="page-container directory-layout">
    <section class="page-section">
      <h1>Church Directory</h1>
      <p class="subtitle">Central list of members and key contacts, sorted by birthday (month/day).</p>

      <div class="summary-cards summary-cards-2">
        <div class="summary-card">
          <h3>Upcoming birthdays (next 30 days)</h3>
          <ul class="landing-list">
            {upcoming_html}
          </ul>
          <p class="muted">
            Birthdays are stored as <strong>day + month only</strong>, no year.
          </p>
        </div>

        <div class="summary-card">
          <h3>Actions</h3>
          <ul class="landing-list">
            <li><a href="/directory/new">Add new directory entry</a></li>
            <li><a href="/directory/upcoming">Open full upcoming birthdays view</a></li>
            <li><a href="/directory/export/birthdays">Download birthdays as CSV</a></li>
            <li><a href="/directory/month/{current_month}">View birthdays for this month</a></li>
            <li><a href="/directory/month/{current_month}">Open birthdays-by-month view (choose any month)</a></li>
            <li><a href="/directory/whatsapp/month/{current_month}">Copy WhatsApp birthdays text for this month</a></li>
            <li><a href="/directory/export/full?month={month_filter or ""}&q={search_q_html}">Download CURRENT view as CSV</a></li>
            <li><a href="/directory/import">Import directory from CSV</a></li>
          </ul>
          <p class="muted">
            Use the CSV for announcements or mailing lists, and WhatsApp text for quick broadcasts.
          </p>
        </div>
      </div>

      <div class="directory-toolbar">
        <form method="get" action="/directory/summary" class="directory-filters">
          <label for="month-filter">Filter by birthday month:</label>
          <select id="month-filter" name="month">
            {month_options_html}
          </select>

          <label for="search-q">Search:</label>
          <input
            type="text"
            id="search-q"
            name="q"
            placeholder="Name, phone, email, department"
            value="{search_q_html}"
          />
          <button type="submit" class="btn btn-small">Apply</button>
        </form>

        <span class="muted">
          Showing birthdays for {month_label_html}. Sorted by 🎂 birthday (month/day).
        </span>
      </div>

      <div class="entries-table-wrapper directory-table-wrapper">
        <table class="entries-table directory-table">
          <thead>
            <tr>
              <th>Last name</th>
              <th>First name</th>
              <th>Department</th>
              <th>Birthday</th>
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
    return html


@directory_bp.route("/directory/new", methods=["GET", "POST"])
@login_required
def directory_new() -> str:
    if not _can_edit_directory():
        abort(403)

    nav_html = build_nav(active="directory")

    if request.method == "POST":
        rows = _load_directory()

        first_name = _normalize_name(request.form.get("first_name"))
        last_name = _normalize_name(request.form.get("last_name"))
        phone = _normalize_name(request.form.get("phone"))
        email = _normalize_name(request.form.get("email"))
        department = _normalize_name(request.form.get("department"))
        birthday_raw = (request.form.get("birthday") or "").strip()
        birthday_dd_mm = _to_dd_mm(birthday_raw)

        rows.append(
            {
                "first_name": first_name,
                "last_name": last_name,
                "phone": phone,
                "email": email,
                "department": department,
                "birthday": birthday_dd_mm,
                "created_at": datetime.utcnow().isoformat(timespec="seconds"),
            }
        )
        _save_directory(rows)
        return redirect(url_for("directory.directory_summary"))

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Add directory entry</title>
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
      <h1>Add person to directory</h1>
      <p class="subtitle">Basic contact and birthday information.</p>

      <form method="post" class="form-card">
        <div class="form-row">
          <label for="first_name">First name</label>
          <input type="text" id="first_name" name="first_name" required />
        </div>

        <div class="form-row">
          <label for="last_name">Last name</label>
          <input type="text" id="last_name" name="last_name" required />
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
          <label for="birthday">Birthday</label>
          <input type="date" id="birthday" name="birthday" />
          <p class="page-footnote">
            Year is ignored internally – we only store day and month (DD-MM).
          </p>
        </div>

        <div class="form-actions">
          <button type="submit" class="btn btn-primary">Save</button>
          <a href="/directory/summary" class="btn">Cancel</a>
        </div>
      </form>
    </section>
  </div>
</body>
</html>
"""
    return html


@directory_bp.route("/directory/view/<int:idx>")
@login_required
def directory_view(idx: int) -> str:
    nav_html = build_nav(active="directory")
    rows = _load_directory()
    if idx < 0 or idx >= len(rows):
        return redirect(url_for("directory.directory_summary"))

    r = rows[idx]

    role = _current_role()
    mask_minister = _mask_phone_email_for_minister()
    can_edit = _can_edit_directory()

    first_name = _normalize_name(r.get("first_name"))
    last_name = _normalize_name(r.get("last_name"))
    department = _normalize_name(r.get("department"))
    birthday_display = _format_birthday_for_display(_directory_row_birthday_raw(r))

    phone = _normalize_name(r.get("phone"))
    email = _normalize_name(r.get("email"))
    if mask_minister and role == "minister":
        phone = "Hidden"
        email = "Hidden"

    edit_btn = ""
    if can_edit:
        edit_btn = f'<a href="/directory/edit/{idx}" class="btn btn-primary">Edit</a>'

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>View directory entry</title>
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
      <h1>Directory entry</h1>
      <p class="subtitle">Read-only details for this person.</p>

      <div class="form-card">
        <div class="form-row"><strong>First name:</strong> {escape(first_name)}</div>
        <div class="form-row"><strong>Last name:</strong> {escape(last_name)}</div>
        <div class="form-row"><strong>Department:</strong> {escape(department)}</div>
        <div class="form-row"><strong>Birthday:</strong> {escape(birthday_display)}</div>
        <div class="form-row"><strong>Phone:</strong> {escape(phone)}</div>
        <div class="form-row"><strong>Email:</strong> {escape(email)}</div>
      </div>

      <div class="form-actions">
        {edit_btn}
        <a href="/directory/summary" class="btn">Back to directory</a>
      </div>
    </section>
  </div>
</body>
</html>
"""
    return html


@directory_bp.route("/directory/edit/<int:idx>", methods=["GET", "POST"])
@login_required
def directory_edit(idx: int) -> str:
    if not _can_edit_directory():
        abort(403)

    nav_html = build_nav(active="directory")
    rows = _load_directory()
    if idx < 0 or idx >= len(rows):
        return redirect(url_for("directory.directory_summary"))

    if request.method == "POST":
        first_name = _normalize_name(request.form.get("first_name"))
        last_name = _normalize_name(request.form.get("last_name"))
        phone = _normalize_name(request.form.get("phone"))
        email = _normalize_name(request.form.get("email"))
        department = _normalize_name(request.form.get("department"))
        birthday_raw = (request.form.get("birthday") or "").strip()
        birthday_dd_mm = _to_dd_mm(birthday_raw)

        rows[idx].update(
            {
                "first_name": first_name,
                "last_name": last_name,
                "phone": phone,
                "email": email,
                "department": department,
                "birthday": birthday_dd_mm,
            }
        )
        _save_directory(rows)
        return redirect(url_for("directory.directory_summary"))

    r = rows[idx]
    first_name = _normalize_name(r.get("first_name"))
    last_name = _normalize_name(r.get("last_name"))
    phone = _normalize_name(r.get("phone"))
    email = _normalize_name(r.get("email"))
    department = _normalize_name(r.get("department"))
    birthday_input = _birthday_to_input_date(_directory_row_birthday_raw(r))

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Edit directory entry</title>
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
      <h1>Edit person in directory</h1>
      <p class="subtitle">Update contact and birthday information.</p>

      <form method="post" class="form-card">
        <div class="form-row">
          <label for="first_name">First name</label>
          <input type="text" id="first_name" name="first_name" value="{escape(first_name)}" required />
        </div>

        <div class="form-row">
          <label for="last_name">Last name</label>
          <input type="text" id="last_name" name="last_name" value="{escape(last_name)}" required />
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
          <label for="birthday">Birthday</label>
          <input type="date" id="birthday" name="birthday" value="{escape(birthday_input)}" />
          <p class="page-footnote">Year is ignored internally – we only store day and month (DD-MM).</p>
        </div>

        <div class="form-actions">
          <button type="submit" class="btn btn-primary">Save changes</button>
          <a href="/directory/summary" class="btn">Cancel</a>
        </div>
      </form>
    </section>
  </div>
</body>
</html>
"""
    return html


@directory_bp.route("/directory/delete/<int:idx>")
@login_required
def directory_delete(idx: int):
    if not _can_edit_directory():
        abort(403)

    rows = _load_directory()
    if 0 <= idx < len(rows):
        rows.pop(idx)
        _save_directory(rows)

    return redirect(url_for("directory.directory_summary"))


@directory_bp.route("/directory/upcoming")
@login_required
def directory_upcoming() -> str:
    nav_html = build_nav(active="directory")

    rows = _load_directory()
    today = date.today()

    role = _current_role()
    mask_minister = _mask_phone_email_for_minister()

    upcoming: List[Dict[str, Any]] = []
    for r in rows:
        b_raw = _directory_row_birthday_raw(r)
        days = _days_until_next_birthday(b_raw, today)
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
                    "first_name": _normalize_name(r.get("first_name")),
                    "last_name": _normalize_name(r.get("last_name")),
                    "department": _normalize_name(r.get("department")),
                    "phone": phone,
                    "email": email,
                    "birthday": b_raw,
                    "days": days,
                }
            )

    upcoming_sorted = sorted(upcoming, key=lambda x: x["days"])

    rows_html_parts: List[str] = []
    for u in upcoming_sorted:
        name = f"{u['last_name']}, {u['first_name']}".strip(", ")
        birthday_display = _format_birthday_for_display(u["birthday"])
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
              <td>{escape(name)}</td>
              <td>{escape(u["department"])}</td>
              <td>{escape(birthday_display)}</td>
              <td>{escape(days_text)}</td>
              <td>{escape(u["phone"])}</td>
              <td>{escape(u["email"])}</td>
            </tr>
            """
        )

    if not rows_html_parts:
        rows_html = """
        <tr>
          <td colspan="6" class="empty-row">No birthdays in the next 30 days.</td>
        </tr>
        """
    else:
        rows_html = "\n".join(rows_html_parts)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Upcoming birthdays</title>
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
      <h1>Upcoming birthdays</h1>
      <p class="subtitle">Birthdays happening in the next 30 days, sorted by how soon they are.</p>

      <div class="entries-table-wrapper summary-table">
        <table class="entries-table summary-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Department</th>
              <th>Birthday</th>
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
        <a href="/directory/summary" class="btn">Back to directory</a>
      </div>
    </section>
  </div>
</body>
</html>
"""
    return html


@directory_bp.route("/directory/export/birthdays")
@login_required
def directory_export_birthdays():
    rows = _load_directory()
    rows_sorted = sorted(rows, key=lambda r: _birthday_sort_key(_directory_row_birthday_raw(r)))

    lines: List[str] = ["Last name,First name,Department,Birthday,Phone,Email"]
    for r in rows_sorted:
        ln = _normalize_name(r.get("last_name"))
        fn = _normalize_name(r.get("first_name"))
        dept = _normalize_name(r.get("department"))
        phone = _normalize_name(r.get("phone"))
        email = _normalize_name(r.get("email"))
        birthday = _format_birthday_for_display(_directory_row_birthday_raw(r))
        lines.append(f"{ln},{fn},{dept},{birthday},{phone},{email}")

    resp = make_response("\n".join(lines))
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=birthdays.csv"
    return resp


@directory_bp.route("/directory/export/full")
@login_required
def directory_export_full():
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

    lines: List[str] = ["Last name,First name,Department,Birthday,Phone,Email"]
    for r in filtered_rows:
        ln = _normalize_name(r.get("last_name"))
        fn = _normalize_name(r.get("first_name"))
        dept = _normalize_name(r.get("department"))
        phone = _normalize_name(r.get("phone"))
        email = _normalize_name(r.get("email"))
        birthday = _format_birthday_for_display(_directory_row_birthday_raw(r))
        lines.append(f"{ln},{fn},{dept},{birthday},{phone},{email}")

    resp = make_response("\n".join(lines))
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=directory_full.csv"
    return resp


@directory_bp.route("/directory/import", methods=["GET", "POST"])
@login_required
def directory_import() -> str:
    if not _can_edit_directory():
        abort(403)

    nav_html = build_nav(active="directory")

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
                    dept = _normalize_name(row.get("department"))
                    phone = _normalize_name(row.get("phone"))
                    email = _normalize_name(row.get("email"))
                    birthday_raw = _normalize_name(row.get("birthday"))
                    birthday_dd_mm = _to_dd_mm(birthday_raw)

                    if not fn and not ln:
                        continue

                    new_rows.append(
                        {
                            "first_name": fn,
                            "last_name": ln,
                            "department": dept,
                            "phone": phone,
                            "email": email,
                            "birthday": birthday_dd_mm,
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
  <title>Import directory CSV</title>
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
      <h1>Import directory (CSV)</h1>
      <p class="subtitle">{escape(msg)}</p>
      <div class="landing-actions">
        <a href="/directory/summary" class="btn">Back to directory</a>
      </div>
    </section>
  </div>
</body>
</html>
"""
        return html

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Import directory CSV</title>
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
      <h1>Import directory entries from CSV</h1>
      <p class="subtitle">
        Upload CSV with columns:
        <code>first_name,last_name,department,birthday,phone,email</code>.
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
          <a href="/directory/summary" class="btn">Cancel</a>
        </div>
      </form>
    </section>
  </div>
</body>
</html>
"""
    return html


@directory_bp.route("/directory/export/current")
@login_required
def directory_export_current():
    rows = _load_directory()

    month_param = (request.args.get("month") or "").strip()
    month_filter = int(month_param) if month_param.isdigit() else None
    q = (request.args.get("q") or "").strip()

    filtered = _filter_and_sort_rows(rows, month_filter, q)

    lines = ["Last name,First name,Department,Birthday,Phone,Email"]
    for _, r in filtered:
        lines.append(
            f"{_normalize_name(r.get('last_name'))},"
            f"{_normalize_name(r.get('first_name'))},"
            f"{_normalize_name(r.get('department'))},"
            f"{_format_birthday_for_display(_directory_row_birthday_raw(r))},"
            f"{_normalize_name(r.get('phone'))},"
            f"{_normalize_name(r.get('email'))}"
        )

    resp = make_response("\n".join(lines))
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=directory_current.csv"
    return resp


@directory_bp.route(
    "/directory/whatsapp/month/<int:month>",
    endpoint="directory_whatsapp_month_view",
)
@login_required
def directory_whatsapp_month(month: int) -> str:
    nav_html = build_nav(active="directory")

    if month < 1 or month > 12:
        return redirect(url_for("directory.directory_summary"))

    rows = _load_directory()

    # Filter to month and sort by birthday calendar order + names
    filtered_indexed = _filter_and_sort_rows(rows, month, search_q=None)
    filtered_rows = [r for _, r in filtered_indexed]

    month_name = MONTH_NAMES[month - 1]

    # Build message lines
    lines: List[str] = []
    lines.append(f"*🎉 {month_name} Birthdays*")
    lines.append("")

    if not filtered_rows:
        lines.append("No birthdays recorded for this month.")
    else:
        for r in filtered_rows:
            fn = _normalize_name(r.get("first_name"))
            ln = _normalize_name(r.get("last_name"))
            name = f"{fn} {ln}".strip()

            b = _directory_row_birthday_raw(r)
            b_disp = _format_birthday_for_display(b)

            if not name:
                continue

            lines.append(f"• {name} — {b_disp}")

    lines.append("")
    lines.append("*Happy birthday in advance!* 🎂🎁")

    message = "\n".join(lines)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>WhatsApp Birthdays - {escape(month_name)}</title>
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
      <h1>WhatsApp birthdays text</h1>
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
          <a class="btn" href="/directory/summary?month={month}">Back to directory (filtered)</a>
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
    return html