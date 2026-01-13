# backend/churchops/routes/attendance.py

from __future__ import annotations

import json
from pathlib import Path
from datetime import date
from typing import Any, Dict, List

from flask import Blueprint, current_app, g, redirect, request, url_for, session
from flask_login import login_required
from flask_wtf.csrf import generate_csrf

from churchops.access_control import permission_required
from churchops.services.csv_export import export_csv_response
from ..models import User, db  # kept in case you use later
from churchops.layout import build_nav

attendance_bp = Blueprint("attendance", __name__)


# ---------- tenant-scoped storage ----------

def _tenant_slug() -> str:
    try:
        tid = getattr(g, "tenant_id", None) or "demo"
        tid = str(tid).strip().lower()
        return tid or "demo"
    except Exception:
        return "demo"


def _tenant_data_file() -> Path:
    """
    Per-tenant JSON storage:
      instance/tenants/<tenant_slug>/attendance_data.json
    Falls back to ./instance if instance_path not available.
    """
    slug = _tenant_slug()

    try:
        base = Path(current_app.instance_path)
    except Exception:
        base = Path(".") / "instance"

    tenant_dir = base / "tenants" / slug
    tenant_dir.mkdir(parents=True, exist_ok=True)

    return tenant_dir / "attendance_data.json"


# ---------- helpers ----------

def load_attendance() -> List[Dict[str, Any]]:
    path = _tenant_data_file()
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_attendance(records: List[Dict[str, Any]]) -> None:
    path = _tenant_data_file()
    with path.open("w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


# ---------- summary dashboard (church services only) ----------


# -----------------------------
# i18n (English/French)
# -----------------------------
def _lang() -> str:
    try:
        v = getattr(g, "lang", None)
        if v:
            s = str(v).strip().lower()
            if s in {"en", "fr"}:
                return s
    except Exception:
        pass

    try:
        v = session.get("lang") or session.get("language")  # type: ignore[arg-type]
        if v:
            s = str(v).strip().lower()
            if s in {"en", "fr"}:
                return s
    except Exception:
        pass

    return "en"


_FR: Dict[str, str] = {
    "Church Attendance – ChurchOps": "Présence à l'église – ChurchOps",
    "Church Attendance": "Présence à l'église",
    "Summary by service + detailed entries.": "Résumé par service + détails.",
    "Sunday Celebration Service": "Service de célébration du dimanche",
    "Tuesday Bible Study": "Étude biblique du mardi",
    "Wednesday Bible Study": "Étude biblique du mercredi",
    "Power Night Service": "Service Nuit de Puissance",
    "Total Attendance (All Services)": "Présence totale (tous les services)",
    "Enter Attendance": "Saisir la présence",
    "Refresh": "Actualiser",
    "Export CSV": "Exporter CSV",
    "Entries": "Entrées",
    "record(s)": "enregistrement(s)",
    "No attendance records yet.": "Aucun enregistrement de présence pour l’instant.",
    "Adults": "Adultes",
    "Teens": "Ados",
    "Children": "Enfants",
    "Newcomers": "Nouveaux",
    "Enter Attendance – ChurchOps": "Saisir la présence – ChurchOps",
    "Attendance entry": "Saisie de présence",
    "Service Type": "Type de service",
    "Note (optional)": "Note (facultatif)",
    "Save attendance": "Enregistrer la présence",
    "Cancel": "Annuler",
    "Sunday Service, Wednesday Bible Study...": "Service du dimanche, étude biblique du mercredi…",
}


def _apply_i18n(html: str) -> str:
    if not html or _lang() != "fr":
        return html

    out = html
    for en in sorted(_FR.keys(), key=len, reverse=True):
        fr = _FR[en]
        out = out.replace(en, fr)
    return out

@attendance_bp.route("/attendance/summary")
@login_required
@permission_required("attendance", "view")  # <-- FIXED: was "fellowships"
def attendance_summary_page():
    data = load_attendance()

    service_entries = [e for e in data if e.get("context", "service") == "service"]

    totals_by_type: Dict[str, Dict[str, int]] = {}
    for entry in service_entries:
        st = entry.get("service_type", "Other")
        if st not in totals_by_type:
            totals_by_type[st] = {
                "adults": 0,
                "teens": 0,
                "children": 0,
                "newcomers": 0,
                "total": 0,
            }

        a = int(entry.get("adults", 0) or 0)
        te = int(entry.get("teens", 0) or 0)
        c = int(entry.get("children", 0) or 0)
        n = int(entry.get("newcomers", 0) or 0)

        t = totals_by_type[st]
        t["adults"] += a
        t["teens"] += te
        t["children"] += c
        t["newcomers"] += n
        t["total"] += a + te + c + n

    total_all_services = sum(t["total"] for t in totals_by_type.values())

    def card_value(st: str) -> int:
        return totals_by_type.get(st, {}).get("total", 0)

    # rows (sorted by date)
    rows_html = ""
    for entry in sorted(service_entries, key=lambda e: e.get("date", "")):
        a = int(entry.get("adults", 0) or 0)
        te = int(entry.get("teens", 0) or 0)
        c = int(entry.get("children", 0) or 0)
        n = int(entry.get("newcomers", 0) or 0)
        total_row = a + te + c + n

        rows_html += f"""
        <tr>
          <td>{entry.get("date", "")}</td>
          <td>{entry.get("service_type", "")}</td>
          <td class="numeric">{a}</td>
          <td class="numeric">{te}</td>
          <td class="numeric">{c}</td>
          <td class="numeric">{n}</td>
          <td class="numeric">{total_row}</td>
        </tr>
        """

    if not rows_html:
        rows_html = """
        <tr>
          <td colspan="7" class="empty-row">No attendance records yet.</td>
        </tr>
        """

    nav_html = build_nav(active="attendance")
    num_records = len(service_entries)
    tenant_badge = _tenant_slug()

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Attendance Dashboard - ChurchOps</title>
  <link rel="stylesheet" href="/static/style.css?v=3">
</head>
<body>
  {nav_html}
  <div class="page-container">
    <h1>Attendance Dashboard</h1>
    <p class="subtitle">
      Headcount by service type for adults, teens and children.
      <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{tenant_badge}</b></span>
    </p>

    <div class="subnav">
      <a href="/attendance/summary" class="subnav-link active">Church attendance</a>
      <a href="/fellowships/attendance" class="subnav-link">House fellowship attendance</a>
    </div>

    <div class="summary-cards summary-cards-4">
      <div class="summary-card">
        <h3>Sunday Service</h3>
        <div class="value">{card_value("Sunday Service")}</div>
      </div>
      <div class="summary-card">
        <h3>Wednesday Bible Study</h3>
        <div class="value">{card_value("Wednesday Bible Study")}</div>
      </div>
      <div class="summary-card">
        <h3>Power Night Service</h3>
        <div class="value">{card_value("Power Night Service")}</div>
      </div>
      <div class="summary-card summary-card-total">
        <h3>Total Attendance (All Services)</h3>
        <div class="value">{total_all_services}</div>
      </div>
    </div>

    <div class="toolbar">
      <a class="btn btn-primary" href="/attendance/form">Enter Attendance</a>
      <a class="btn" href="/attendance/summary">Refresh</a>
      <a class="btn" href="/attendance/export.csv">Export CSV</a>
    </div>

    <div class="card-section">
      <div class="card-section-header">
        <h2>Entries</h2>
        <button
          type="button"
          class="link-button"
          onclick="toggleSection('attendance-entries')">
          {num_records} record(s)
        </button>
      </div>
      <div class="card-section-body" id="attendance-entries">
        <table class="entries-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Service Type</th>
              <th class="numeric">Adults</th>
              <th class="numeric">Teens</th>
              <th class="numeric">Children</th>
              <th class="numeric">Newcomers</th>
              <th class="numeric">Total</th>
            </tr>
          </thead>
          <tbody>
            {rows_html}
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    function toggleSection(id) {{
      var el = document.getElementById(id);
      if (!el) return;
      if (el.style.display === "none") {{
        el.style.display = "";
      }} else {{
        el.style.display = "none";
      }}
    }}
  </script>
</body>
</html>
"""
    html = _apply_i18n(html)
    return html


# ---------- form (GET + POST) ----------

@attendance_bp.route("/attendance/form", methods=["GET", "POST"])
@login_required
@permission_required("attendance", "edit")
def attendance_form_page():
    nav_html = build_nav("attendance")

    if request.method == "POST":
        records = load_attendance()

        entry_date = request.form.get("date") or date.today().isoformat()
        service_type = request.form.get("service_type", "").strip()
        adults = int(request.form.get("adults") or 0)
        teens = int(request.form.get("teens") or 0)
        children = int(request.form.get("children") or 0)
        newcomers = int(request.form.get("newcomers") or 0)
        note = request.form.get("note", "").strip()

        records.append(
            {
                "context": "service",
                "date": entry_date,
                "service_type": service_type,
                "adults": adults,
                "teens": teens,
                "children": children,
                "newcomers": newcomers,
                "note": note,
            }
        )
        save_attendance(records)
        return redirect(url_for("attendance.attendance_summary_page"))

    today = date.today().isoformat()
    tenant_badge = _tenant_slug()
    csrf_token = generate_csrf()

    html = f"""
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <title>Enter Attendance – ChurchOps</title>
    <link rel="stylesheet" href="/static/style.css?v=3">
</head>
<body>
{nav_html}
<div class="page-container">
    <h1>Enter Attendance</h1>
    <p class="subtitle">
        Record attendance for a specific church service.
        <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{tenant_badge}</b></span>
    </p>

    <form method="post" class="form-card">
        <input type="hidden" name="csrf_token" value="{csrf_token}">

        <div class="form-row">
            <label for="date">Date</label>
            <input id="date" name="date" type="date" required value="{today}">
        </div>

        <div class="form-row">
            <label for="service_type">Service Type</label>
            <input id="service_type" name="service_type" type="text"
                   placeholder="Sunday Service, Wednesday Bible Study..." required>
        </div>

        <div class="form-grid">
            <div class="form-row">
                <label for="adults">Adults</label>
                <input id="adults" name="adults" type="number" min="0" value="0">
            </div>
            <div class="form-row">
                <label for="teens">Teens</label>
                <input id="teens" name="teens" type="number" min="0" value="0">
            </div>
            <div class="form-row">
                <label for="children">Children</label>
                <input id="children" name="children" type="number" min="0" value="0">
            </div>
            <div class="form-row">
                <label for="newcomers">Newcomers</label>
                <input id="newcomers" name="newcomers" type="number" min="0" value="0">
            </div>
        </div>

        <div class="form-row">
            <label for="note">Note (optional)</label>
            <textarea id="note" name="note" rows="2"></textarea>
        </div>

        <div class="form-actions">
            <button type="submit" class="btn btn-primary">Save attendance</button>
            <a href="/attendance/summary" class="btn">Cancel</a>
        </div>
    </form>
</div>
</body>
</html>
"""
    html = _apply_i18n(html)
    return html


@attendance_bp.route("/attendance/export.csv")
@login_required
@permission_required("attendance", "view")
def attendance_export_csv():
    return export_csv_response("attendance")
