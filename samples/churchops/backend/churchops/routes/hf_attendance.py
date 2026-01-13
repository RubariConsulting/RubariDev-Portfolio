# backend/churchops/routes/hf_attendance.py

import json
import io
import csv
from pathlib import Path
from datetime import date
from typing import List, Dict, Any

from flask import Blueprint, request, redirect, url_for, Response, current_app, session, g
from flask_login import login_required
from flask_wtf.csrf import generate_csrf
from markupsafe import escape

from churchops.access_control import permission_required
from churchops.layout import build_nav

hf_attendance_bp = Blueprint("hf_attendance", __name__)

# Legacy global file (kept for backward compatibility / fallback)
LEGACY_DATA_FILE = Path(__file__).resolve().parents[1] / "attendance_data.json"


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


def _data_file() -> Path:
    # Tenant-first attendance store (services + hf)
    return _tenant_file("attendance_data.json")


# -----------------------------
# CSRF helper
# -----------------------------
def _csrf_input() -> str:
    try:
        token = generate_csrf()
        return f'<input type="hidden" name="csrf_token" value="{escape(token)}" />'
    except Exception:
        return ""


# ---------- helpers ----------



# -----------------------------
# i18n (English/French)
# -----------------------------

def _lang() -> str:
    """Return current UI language code ('en' or 'fr')."""
    try:
        v = getattr(g, "lang", None) or getattr(g, "locale", None)
        if v:
            s = str(v).strip().lower()
            if s.startswith("fr"):
                return "fr"
            if s.startswith("en"):
                return "en"
    except Exception:
        pass

    try:
        v = session.get("lang") or session.get("language")
        if v:
            s = str(v).strip().lower()
            if s.startswith("fr"):
                return "fr"
            if s.startswith("en"):
                return "en"
    except Exception:
        pass

    return "en"


_FR: Dict[str, str] = {
    'House Fellowship Attendance': 'Présence aux cellules',
    'Attendance Dashboard': 'Tableau de présence',
    'Totals by Fellowship': 'Totaux par cellule',
    'Total HF Attendance (All Fellowships)': 'Présence totale aux cellules (toutes les cellules)',
    'Total Attendance': 'Présence totale',
    'Enter HF attendance': 'Saisir la présence (cellule)',
    'Show detailed entries': 'Afficher les détails',
    'Hide detailed entries': 'Masquer les détails',
    'Entries': 'Entrées',
    'Export CSV': 'Exporter CSV',
    'All Fellowships': 'Toutes les cellules',
    'Fellowship': 'Cellule',
    'Date': 'Date',
    'Adults': 'Adultes',
    'Teens': 'Adolescents',
    'Children': 'Enfants',
    'Newcomers': 'Nouveaux',
    'Note (optional)': 'Note (facultatif)',
    'Note': 'Note',
    'Save attendance': 'Enregistrer',
    'Cancel': 'Annuler',
    'Church attendance': "Présence à l'église",
    'House fellowship attendance': 'Présence aux cellules',
    'Record attendance for a specific house fellowship meeting.': 'Enregistrez la présence pour une réunion de cellule spécifique.',
    'No house fellowship attendance records yet.': 'Aucun enregistrement de présence aux cellules pour le moment.',
    'No detailed entries yet.': 'Aucun détail pour le moment.',
    'Total': 'Total',
    'record(s)': 'enregistrement(s)',
}


def _apply_i18n(html: str) -> str:
        """Apply FR string replacements to an HTML blob when lang=fr."""
        if _lang() != "fr":
            return html

        # Replace longer strings first to avoid partial overlaps.
        for en in sorted(_FR.keys(), key=len, reverse=True):
            html = html.replace(en, _FR[en])
        return html


def load_attendance() -> List[Dict[str, Any]]:
    """Load ALL attendance records (services + house fellowships), tenant-first with legacy fallback."""
    tenant_path = _data_file()

    # 1) Tenant-first
    if tenant_path.exists():
        try:
            with tenant_path.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    # 2) Legacy fallback if tenant file not created yet
    if not LEGACY_DATA_FILE.exists():
        return []
    try:
        with LEGACY_DATA_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_attendance(records: List[Dict[str, Any]]) -> None:
    """Save ALL attendance records back to JSON (tenant-scoped)."""
    path = _data_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


# ---------- summary dashboard ----------

@hf_attendance_bp.route("/fellowships/attendance")
@login_required
@permission_required("fellowships", "view")
def hf_attendance_summary_page():
    data = load_attendance()

    # Only house fellowship entries (context = "hf")
    hf_entries = [e for e in data if e.get("context") == "hf"]

    # Aggregate totals by fellowship
    totals_by_fellowship: Dict[str, Dict[str, int]] = {}
    for entry in hf_entries:
        name = entry.get("fellowship", "Unknown fellowship") or "Unknown fellowship"
        if name not in totals_by_fellowship:
            totals_by_fellowship[name] = {
                "adults": 0,
                "teens": 0,
                "children": 0,
                "newcomers": 0,
                "total": 0,
            }

        t = totals_by_fellowship[name]
        a = int(entry.get("adults", 0) or 0)
        te = int(entry.get("teens", 0) or 0)
        c = int(entry.get("children", 0) or 0)
        n = int(entry.get("newcomers", 0) or 0)

        t["adults"] += a
        t["teens"] += te
        t["children"] += c
        t["newcomers"] += n
        t["total"] += a + te + c + n

    total_all_fellowships = sum(t["total"] for t in totals_by_fellowship.values())

    nav_html = build_nav("hf_attendance")

    # Totals table rows
    totals_rows_html = ""
    for fellowship_name, t in sorted(totals_by_fellowship.items()):
        totals_rows_html += f"""
        <tr>
            <td>{fellowship_name}</td>
            <td class="num">{t['adults']}</td>
            <td class="num">{t['teens']}</td>
            <td class="num">{t['children']}</td>
            <td class="num">{t['newcomers']}</td>
            <td class="num">{t['total']}</td>
        </tr>
        """

    if not totals_rows_html:
        totals_rows_html = """
        <tr>
            <td colspan="6" class="empty-row">
                No house fellowship attendance records yet.
            </td>
        </tr>
        """

    # Detailed entries rows (newest first)
    details_rows_html = ""
    sorted_entries = sorted(hf_entries, key=lambda x: x.get("date", ""), reverse=True)

    for e in sorted_entries:
        a = int(e.get("adults", 0) or 0)
        te = int(e.get("teens", 0) or 0)
        c = int(e.get("children", 0) or 0)
        n = int(e.get("newcomers", 0) or 0)
        total = a + te + c + n

        details_rows_html += f"""
        <tr>
            <td>{e.get('date', '')}</td>
            <td>{e.get('fellowship', '')}</td>
            <td class="num">{a}</td>
            <td class="num">{te}</td>
            <td class="num">{c}</td>
            <td class="num">{n}</td>
            <td class="num">{total}</td>
            <td>{e.get('note', '')}</td>
        </tr>
        """

    if not details_rows_html:
        details_rows_html = """
        <tr>
            <td colspan="8" class="empty-row">
                No detailed entries yet.
            </td>
        </tr>
        """

    html = f"""
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <title>House Fellowship Attendance – ChurchOps</title>
    <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
{nav_html}
<div class="page-container">

    <h1>Attendance Dashboard</h1>
    <p class="subtitle">
        Headcount by house fellowship for adults, teens, children and newcomers.
    </p>

    <div class="subnav">
        <a href="/attendance/summary" class="subnav-link">
            Church attendance
        </a>
        <a href="/fellowships/attendance" class="subnav-link active">
            House fellowship attendance
        </a>
    </div>

    <div class="summary-cards summary-cards-1">
        <div class="summary-card summary-card-total">
            <h3>Total HF Attendance (All Fellowships)</h3>
            <div class="value">{total_all_fellowships}</div>
        </div>
    </div>

    <h2>Totals by Fellowship</h2>

    <div class="toolbar">
        <span>{len(hf_entries)} record(s)</span>
        <a class="btn btn-primary" href="/fellowships/attendance/form">
            Enter HF attendance
        </a>
        <button class="btn" id="toggle-details">Show detailed entries</button>
        <a class="btn" href="/fellowships/hf_attendance/export.csv">Export CSV</a>
    </div>

    <table class="entries-table">
        <thead>
            <tr>
                <th>Fellowship</th>
                <th class="num">Adults</th>
                <th class="num">Teens</th>
                <th class="num">Children</th>
                <th class="num">Newcomers</th>
                <th class="num">Total Attendance</th>
            </tr>
        </thead>
        <tbody>
            {totals_rows_html}
        </tbody>
    </table>

    <div id="details-panel" style="display:none; margin-top: 20px;">
        <h2>Entries</h2>
        <table class="entries-table">
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Fellowship</th>
                    <th class="num">Adults</th>
                    <th class="num">Teens</th>
                    <th class="num">Children</th>
                    <th class="num">Newcomers</th>
                    <th class="num">Total</th>
                    <th>Note</th>
                </tr>
            </thead>
            <tbody>
                {details_rows_html}
            </tbody>
        </table>
    </div>

</div>

<script>
document.addEventListener("DOMContentLoaded", function() {{
    var btn = document.getElementById("toggle-details");
    var panel = document.getElementById("details-panel");
    if (!btn || !panel) return;

    function updateLabel() {{
        if (panel.style.display === "none" || panel.style.display === "") {{
            btn.textContent = "Show detailed entries";
        }} else {{
            btn.textContent = "Hide detailed entries";
        }}
    }}

    btn.addEventListener("click", function() {{
        if (panel.style.display === "none" || panel.style.display === "") {{
            panel.style.display = "block";
        }} else {{
            panel.style.display = "none";
        }}
        updateLabel();
    }});

    panel.style.display = "none";
    updateLabel();
}});
</script>

</body>
</html>
"""
    html = _apply_i18n(html)
    return html


# ---------- data entry form (same width as other forms) ----------

@hf_attendance_bp.route("/fellowships/attendance/form", methods=["GET", "POST"])
@login_required
@permission_required("fellowships", "edit")
def hf_attendance_form():
    nav_html = build_nav("hf_attendance")

    if request.method == "POST":
        records = load_attendance()

        entry_date = request.form.get("date") or date.today().isoformat()
        fellowship = request.form.get("fellowship", "").strip()
        adults = int(request.form.get("adults") or 0)
        teens = int(request.form.get("teens") or 0)
        children = int(request.form.get("children") or 0)
        newcomers = int(request.form.get("newcomers") or 0)
        note = request.form.get("note", "").strip()

        new_entry = {
            "context": "hf",
            "date": entry_date,
            "fellowship": fellowship,
            "adults": adults,
            "teens": teens,
            "children": children,
            "newcomers": newcomers,
            "note": note,
        }
        records.append(new_entry)
        save_attendance(records)

        return redirect(url_for("hf_attendance.hf_attendance_summary_page"))

    today = date.today().isoformat()
    csrf_html = _csrf_input()

    html = f"""
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <title>House Fellowship Attendance – ChurchOps</title>
    <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
    <link rel="stylesheet" href="/static/style.css?v=3">
</head>
<body>
{nav_html}
<div class="page-container">

    <h1>House Fellowship Attendance</h1>
    <p class="subtitle">
        Record attendance for a specific house fellowship meeting.
    </p>

    <form class="form-card" method="post">
        {csrf_html}

        <div class="form-row">
            <label for="date">Date</label>
            <input type="date" id="date" name="date" required value="{today}">
        </div>

        <div class="form-row">
            <label for="fellowship">Fellowship</label>
            <input
                type="text"
                id="fellowship"
                name="fellowship"
                placeholder="e.g., East Side House Fellowship"
                required
            >
        </div>

        <div class="form-grid">
            <div class="form-row">
                <label for="adults">Adults</label>
                <input type="number" id="adults" name="adults" min="0" value="0">
            </div>
            <div class="form-row">
                <label for="teens">Teens</label>
                <input type="number" id="teens" name="teens" min="0" value="0">
            </div>
            <div class="form-row">
                <label for="children">Children</label>
                <input type="number" id="children" name="children" min="0" value="0">
            </div>
            <div class="form-row">
                <label for="newcomers">Newcomers</label>
                <input type="number" id="newcomers" name="newcomers" min="0" value="0">
            </div>
        </div>

        <div class="form-row">
            <label for="note">Note (optional)</label>
            <textarea id="note" name="note" rows="2"></textarea>
        </div>

        <div class="form-actions">
            <button type="submit" class="btn btn-primary">Save attendance</button>
            <a href="/fellowships/attendance" class="btn">Cancel</a>
        </div>
    </form>

</div>
</body>
</html>
"""
    html = _apply_i18n(html)
    return html


# ---------- CSV export JUST for HF attendance ----------

@hf_attendance_bp.route("/fellowships/hf_attendance/export.csv")
@login_required
@permission_required("fellowships", "view")
def hf_attendance_export_csv():
    """
    Export house fellowship attendance records (context='hf') to CSV.
    """
    records = load_attendance()
    hf_entries = [e for e in records if e.get("context") == "hf"]

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(
        [
            "Date",
            "Fellowship",
            "Adults",
            "Teens",
            "Children",
            "Newcomers",
            "Total",
            "Note",
        ]
    )

    for e in hf_entries:
        adults = int(e.get("adults", 0) or 0)
        teens = int(e.get("teens", 0) or 0)
        children = int(e.get("children", 0) or 0)
        newcomers = int(e.get("newcomers", 0) or 0)
        total = adults + teens + children + newcomers

        writer.writerow(
            [
                e.get("date", ""),
                e.get("fellowship", ""),
                adults,
                teens,
                children,
                newcomers,
                total,
                e.get("note", ""),
            ]
        )

    csv_data = output.getvalue()
    output.close()

    return Response(
        csv_data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=house_fellowships_attendance.csv"},
    )
