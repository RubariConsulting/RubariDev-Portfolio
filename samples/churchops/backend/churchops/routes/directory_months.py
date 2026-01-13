# backend/churchops/routes/directory_months.py

from __future__ import annotations

from datetime import date
from typing import List, Dict, Any

from flask import redirect, url_for, make_response
from flask_login import login_required
from markupsafe import escape

from churchops.layout import build_nav
from .directory import (
    directory_bp,
    _load_directory,
    _normalize_name,
    _directory_row_birthday_raw,
    _parse_birthday_dd_mm,
    _format_birthday_for_display,
)

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _valid_month_or_none(month: int) -> int | None:
    if 1 <= month <= 12:
        return month
    return None


@directory_bp.route("/directory/month/<int:month>")
@login_required
def directory_birthdays_by_month(month: int) -> str:
    """
    Show all birthdays for a given month (1–12).
    """
    nav_html = build_nav(active="directory")
    month = _valid_month_or_none(month) or date.today().month
    month_name = MONTH_NAMES[month - 1]

    rows = _load_directory()

    # Filter rows for this month
    month_rows: List[Dict[str, Any]] = []
    for r in rows:
        b_raw = _directory_row_birthday_raw(r)
        dd, mm = _parse_birthday_dd_mm(b_raw)
        if mm == month:
            month_rows.append(r)

    # Sort by day, then last name, first name
    def sort_key(r: Dict[str, Any]):
        b_raw = _directory_row_birthday_raw(r)
        dd, mm = _parse_birthday_dd_mm(b_raw)
        dd = dd or 99
        ln = (_normalize_name(r.get("last_name"))).lower()
        fn = (_normalize_name(r.get("first_name"))).lower()
        return (dd, ln, fn)

    month_rows_sorted = sorted(month_rows, key=sort_key)

    # Build table HTML
    rows_html_parts: List[str] = []
    for r in month_rows_sorted:
        first_name = escape(_normalize_name(r.get("first_name")))
        last_name = escape(_normalize_name(r.get("last_name")))
        dept = escape(_normalize_name(r.get("department")))
        phone = escape(_normalize_name(r.get("phone")))
        email = escape(_normalize_name(r.get("email")))
        b_raw = _directory_row_birthday_raw(r)
        birthday_display = escape(_format_birthday_for_display(b_raw))

        rows_html_parts.append(
            f"""
            <tr>
              <td>{last_name}</td>
              <td>{first_name}</td>
              <td>{birthday_display}</td>
              <td>{dept}</td>
              <td>{phone}</td>
              <td>{email}</td>
            </tr>
            """
        )

    if not rows_html_parts:
        rows_html = """
        <tr>
          <td colspan="6" class="empty-row">
            No birthdays recorded for this month.
          </td>
        </tr>
        """
    else:
        rows_html = "\n".join(rows_html_parts)

    # Month selector
    month_options: List[str] = []
    for i, name in enumerate(MONTH_NAMES, start=1):
        selected = " selected" if i == month else ""
        month_options.append(
            f'<option value="{i}"{selected}>{i:02d} – {escape(name)}</option>'
        )
    month_options_html = "\n".join(month_options)

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Birthdays in {escape(month_name)}</title>
  <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/style.css?v=4">
  <style>
    .month-toolbar {{
      display: flex;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 0.75rem;
      font-size: 0.85rem;
    }}
    .month-select {{
      padding: 4px 8px;
      font-size: 0.8rem;
      border-radius: 6px;
      border: 1px solid rgba(148, 163, 184, 0.8);
      background: #f9fafb;
    }}
    body.dark-mode .month-select {{
      background: #020617;
      border-color: rgba(51, 65, 85, 0.9);
      color: #e5e7eb;
    }}
  </style>
  <script>
    function onMonthChange(sel) {{
      const value = sel.value;
      if (value) {{
        window.location.href = "/directory/month/" + value;
      }}
    }}
  </script>
</head>
<body>
  <div class="mobile-header">
      <button class="menu-toggle" onclick="document.body.classList.toggle('menu-open')">
          ☰
      </button>
      <div class="mobile-title">ChurchOps</div>
  </div>
  {nav_html}

  <div class="page-container">
    <section class="page-section">
      <h1>Birthdays in {escape(month_name)}</h1>
      <p class="subtitle">
        All recorded birthdays happening in this month.
      </p>

      <div class="month-toolbar">
        <label for="month-select" class="muted">Jump to month:</label>
        <select id="month-select" class="month-select" onchange="onMonthChange(this)">
          {month_options_html}
        </select>
        <a href="/directory/whatsapp/month/{month}" class="btn btn-small">
          Copy WhatsApp announcement
        </a>
        <a href="/directory/summary" class="btn btn-small">Back to directory</a>
      </div>

      <div class="entries-table-wrapper summary-table">
        <table class="entries-table summary-table">
          <thead>
            <tr>
              <th>Last name</th>
              <th>First name</th>
              <th>Birthday</th>
              <th>Department</th>
              <th>Phone</th>
              <th>Email</th>
            </tr>
          </thead>
          <tbody>
            {rows_html}
          </tbody>
        </table>
      </div>
    </section>
  </div>
</body>
</html>
"""
    return html


@directory_bp.route("/directory/whatsapp/month/<int:month>")
@login_required
def directory_whatsapp_month(month: int):
    """
    Produce a WhatsApp-friendly text block listing all birthdays in a given month.
    """
    month = _valid_month_or_none(month) or date.today().month
    month_name = MONTH_NAMES[month - 1]

    rows = _load_directory()

    month_rows: List[Dict[str, Any]] = []
    for r in rows:
        b_raw = _directory_row_birthday_raw(r)
        dd, mm = _parse_birthday_dd_mm(b_raw)
        if mm == month:
            month_rows.append(r)

    def sort_key(r: Dict[str, Any]):
        b_raw = _directory_row_birthday_raw(r)
        dd, mm = _parse_birthday_dd_mm(b_raw)
        dd = dd or 99
        ln = (_normalize_name(r.get("last_name"))).lower()
        fn = (_normalize_name(r.get("first_name"))).lower()
        return (dd, ln, fn)

    month_rows_sorted = sorted(month_rows, key=sort_key)

    if not month_rows_sorted:
        text = f"No birthdays recorded for {month_name}."
    else:
        lines: List[str] = []
        lines.append(f"🎉 {month_name.upper()} BIRTHDAYS – CHURCH DIRECTORY")
        lines.append("")
        for r in month_rows_sorted:
            fn = _normalize_name(r.get("first_name"))
            ln = _normalize_name(r.get("last_name"))
            dept = _normalize_name(r.get("department"))
            name = (fn + " " + ln).strip()
            b_display = _format_birthday_for_display(_directory_row_birthday_raw(r))
            if dept:
                line = f"- {name} – {b_display} ({dept})"
            else:
                line = f"- {name} – {b_display}"
            lines.append(line)
        text = "\n".join(lines)

    resp = make_response(text)
    resp.headers["Content-Type"] = "text/plain; charset=utf-8"
    return resp