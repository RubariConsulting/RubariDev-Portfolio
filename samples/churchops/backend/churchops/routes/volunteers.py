# backend/churchops/routes/volunteers.py

from __future__ import annotations

import json
import csv
from io import TextIOWrapper
from pathlib import Path
from typing import Any, Dict, List

from flask import Blueprint, request, redirect, url_for, flash, abort, current_app, g
from flask_login import login_required, current_user
from flask_wtf.csrf import generate_csrf

from churchops.access_control import permission_required
from churchops.layout import wrap_page
from churchops.services.csv_export import export_csv_response
from ..models import User, Tenant, db


def _filter_volunteers_for_user(records):
    """
    Limit visible volunteers based on the current user's role/department.
    Works with the 'Departments' field in volunteers_data.json.
    """
    # Admin / Pastor → see everyone
    if getattr(current_user, "is_admin", False) or getattr(current_user, "is_pastor", False):
        return records

    # HOD / Minister → only their department
    if getattr(current_user, "is_hod", False) or getattr(current_user, "is_minister", False):
        dept = (getattr(current_user, "department", "") or "").strip().lower()
        return [v for v in records if (v.get("Departments") or "").strip().lower() == dept]

    # Others → nothing
    return []


# Optional XLSX import
try:
    import openpyxl
except Exception:
    openpyxl = None

volunteers_bp = Blueprint("volunteers", __name__)


# ---------- tenant-scoped storage ----------

def _tenant_slug() -> str:
    """
    Returns the active tenant slug.

    Priority:
      1) g.tenant_slug (if set by middleware)
      2) g.tenant_id -> Tenant.slug lookup (if numeric / int)
      3) g.tenant_id as slug (if it's already a slug string)
      4) "demo"
    """
    try:
        # Prefer explicit slug if your middleware sets it
        slug = getattr(g, "tenant_slug", None)
        if slug:
            slug = str(slug).strip().lower()
            return slug or "demo"

        tid = getattr(g, "tenant_id", None)
        if tid is None:
            return "demo"

        # If tid is int or numeric string, resolve to slug via DB
        if isinstance(tid, int) or (isinstance(tid, str) and tid.strip().isdigit()):
            try:
                t = Tenant.query.get(int(tid))
                if t and getattr(t, "slug", None):
                    s = str(t.slug).strip().lower()
                    return s or "demo"
            except Exception:
                pass
            return str(tid).strip().lower() or "demo"

        # Otherwise treat it as already-a-slug
        s = str(tid).strip().lower()
        return s or "demo"
    except Exception:
        return "demo"


def _tenant_data_file() -> Path:
    """
    Per-tenant JSON storage:
      instance/tenants/<tenant_slug>/volunteers_data.json
    Falls back to ./instance if instance_path not available.
    """
    slug = _tenant_slug()

    try:
        base = Path(current_app.instance_path)
    except Exception:
        base = Path(".") / "instance"

    tenant_dir = base / "tenants" / slug
    tenant_dir.mkdir(parents=True, exist_ok=True)

    return tenant_dir / "volunteers_data.json"


# ---------- Helpers ----------

def load_volunteers() -> List[Dict[str, Any]]:
    path = _tenant_data_file()
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_volunteers(records: List[Dict[str, Any]]) -> None:
    path = _tenant_data_file()
    with path.open("w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)


def _get_user_role_and_dept():
    """
    Helper to read current_user role + department safely.
    """
    role = (getattr(current_user, "role", "") or "").lower()
    dept = getattr(current_user, "department", "")
    if dept is None:
        dept = ""
    return role, dept.strip()


def _filter_visible_records(all_records):
    """
    Visibility rules:
      - admin, pastor  -> see ALL volunteers
      - others (e.g. HOD in future) -> only volunteers in their department
    """
    role, user_dept = _get_user_role_and_dept()

    if role in ("admin", "pastor") or not user_dept:
        return all_records

    visible = []
    for r in all_records:
        dept = (r.get("Departments") or "").strip()
        if dept.lower() == user_dept.lower():
            visible.append(r)
    return visible


# ---------- SUMMARY PAGE ----------
@volunteers_bp.route("/volunteers/summary")
@login_required
@permission_required("volunteers", "view")
def volunteers_summary_page():
    # Load all volunteers from JSON
    all_records = load_volunteers()

    # Apply role/department-based filtering
    visible_records = _filter_volunteers_for_user(all_records)

    # Sort by department, then name
    records_sorted = sorted(
        visible_records,
        key=lambda r: (
            (r.get("Departments", "") or "").lower(),
            (r.get("Last name", "") or "").lower(),
            (r.get("First name", "") or "").lower(),
        ),
    )

    total_volunteers = len(visible_records)
    unique_departments = sorted({r.get("Departments", "") for r in visible_records if r.get("Departments")})
    department_count = len(unique_departments)

    # Build table rows
    rows = ""
    for idx, r in enumerate(records_sorted, start=1):
        sn = r.get("S/N")
        rows += f"""
        <tr>
            <td>{idx}</td>
            <td>{r.get("Title","")}</td>
            <td>{r.get("First name","")}</td>
            <td>{r.get("Last name","")}</td>
            <td>{r.get("Initial","")}</td>
            <td>{r.get("Phone","")}</td>
            <td>{r.get("Departments","")}</td>
            <td>{r.get("Status","Active")}</td>
            <td>{r.get("Role","")}</td>
            <td>
                <a class="btn-sm" href="{url_for('volunteers.edit_volunteer', sn=sn)}">Edit</a>
                <a class="btn-sm btn-danger" href="{url_for('volunteers.delete_volunteer', sn=sn)}"
                   onclick="return confirm('Delete this volunteer?');">Delete</a>
            </td>
        </tr>
        """

    tenant_badge = _tenant_slug()

    body_html = f"""
<div class="page-container">
    <h1>Volunteers</h1>
    <p class="subtitle">
        Volunteer directory by department.
        <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{tenant_badge}</b></span>
    </p>

    <div class="summary-cards summary-cards-2">
        <div class="summary-card summary-card-total">
            <h3>Total Volunteers</h3>
            <div class="value">{total_volunteers}</div>
        </div>
        <div class="summary-card">
            <h3>Departments</h3>
            <div class="value">{department_count}</div>
        </div>
    </div>

    <div class="toolbar">
        <a class="btn btn-primary" href="{url_for('volunteers.add_volunteer')}">Add volunteer</a>
        <a class="btn" href="{url_for('volunteers.volunteers_import_page')}">Import from Excel</a>
        <a class="btn" href="{url_for('volunteers.volunteers_export_csv')}">Export CSV</a>
    </div>

    <table class="entries-table mt-2" id="volunteers-table">
        <thead>
            <tr>
                <th class="sortable" data-col="0" data-type="number">
                    <span class="label">S/N</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="1" data-type="string">
                    <span class="label">Title</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="2" data-type="string">
                    <span class="label">First name</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="3" data-type="string">
                    <span class="label">Last name</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="4" data-type="string">
                    <span class="label">Initial</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="5" data-type="string">
                    <span class="label">Phone</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="6" data-type="string">
                    <span class="label">Departments</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="7" data-type="string">
                    <span class="label">Status</span>
                    <span class="indicator"></span>
                </th>
                <th class="sortable" data-col="8" data-type="string">
                    <span class="label">Role</span>
                    <span class="indicator"></span>
                </th>
                <th>Actions</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>
</div>

<script>
(function() {{
  const table = document.getElementById("volunteers-table");
  if (!table) return;

  const headers = table.querySelectorAll("th.sortable");

  const getCellValue = (row, index) => {{
    const cell = row.children[index];
    return cell ? cell.textContent.trim() : "";
  }};

  const comparer = (index, type, asc) => (a, b) => {{
    let v1 = getCellValue(asc ? a : b, index);
    let v2 = getCellValue(asc ? b : a, index);

    if (type === "number") {{
      const n1 = parseFloat(v1) || 0;
      const n2 = parseFloat(v2) || 0;
      return n1 - n2;
    }}

    return v1.localeCompare(v2, undefined, {{ sensitivity: "base" }});
  }};

  headers.forEach(th => {{
    th.addEventListener("click", () => {{
      const tbody = table.tBodies[0];
      const colIndex = parseInt(th.getAttribute("data-col"), 10);
      const type = th.getAttribute("data-type") || "string";

      const indicator = th.querySelector(".indicator");

      headers.forEach(h => {{
        if (h !== th) {{
          const span = h.querySelector(".indicator");
          if (span) span.textContent = "";
          h.dataset.sortDir = "";
        }}
      }});

      const currentDir = th.dataset.sortDir === "asc" ? "desc" : "asc";
      th.dataset.sortDir = currentDir;
      indicator.textContent = currentDir === "asc" ? "▲" : "▼";

      const rows = Array.from(tbody.querySelectorAll("tr"));
      const asc = currentDir === "asc";
      rows.sort(comparer(colIndex, type, asc));
      rows.forEach(r => tbody.appendChild(r));
    }});
  }});
}})();
</script>
"""
    return wrap_page("Volunteers – ChurchOps", "volunteers", body_html)


# ---------- ADD VOLUNTEER ----------
@volunteers_bp.route("/volunteers/add", methods=["GET", "POST"])
@login_required
@permission_required("volunteers", "edit")
def add_volunteer():
    records = load_volunteers()

    if request.method == "POST":
        new_entry = {
            "S/N": str(len(records) + 1),
            "Title": request.form.get("Title", "").strip(),
            "First name": request.form.get("First name", "").strip(),
            "Last name": request.form.get("Last name", "").strip(),
            "Initial": request.form.get("Initial", "").strip(),
            "Phone": request.form.get("Phone", "").strip(),
            "Departments": request.form.get("Departments", "").strip(),
            "Status": request.form.get("Status", "Active"),
            "Role": request.form.get("Role", "").strip(),
        }

        records.append(new_entry)
        save_volunteers(records)
        return redirect(url_for("volunteers.volunteers_summary_page"))

    csrf_token = generate_csrf()
    tenant_badge = _tenant_slug()

    body_html = f"""
<div class="page-container">
  <h1>Add Volunteer</h1>
  <p class="subtitle">
    Create a new volunteer record.
    <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{tenant_badge}</b></span>
  </p>

  <form method="POST" class="form-card">
    <input type="hidden" name="csrf_token" value="{csrf_token}">

    <label>Title</label>
    <input name="Title" required>

    <label>First name</label>
    <input name="First name" required>

    <label>Last name</label>
    <input name="Last name" required>

    <label>Initial</label>
    <input name="Initial">

    <label>Phone</label>
    <input name="Phone" placeholder="+1 (506) 123 4567">

    <label>Departments</label>
    <input name="Departments" required>

    <label>Status</label>
    <select name="Status">
      <option value="Active">Active</option>
      <option value="Inactive">Inactive</option>
    </select>

    <label>Role</label>
    <input name="Role">

    <div class="form-actions">
      <button class="btn btn-primary" type="submit">Save</button>
      <a class="btn" href="/volunteers/summary">Cancel</a>
    </div>
  </form>
</div>
"""
    return wrap_page("Add Volunteer – ChurchOps", "volunteers", body_html)


# ---------- EDIT VOLUNTEER ----------
@volunteers_bp.route("/volunteers/edit/<sn>", methods=["GET", "POST"])
@login_required
@permission_required("volunteers", "edit")
def edit_volunteer(sn):
    records = load_volunteers()

    record = next((r for r in records if str(r.get("S/N")) == str(sn)), None)
    if not record:
        flash("Volunteer not found.")
        return redirect(url_for("volunteers.volunteers_summary_page"))

    # Enforce edit rights by role/department
    role, user_dept = _get_user_role_and_dept()
    if role not in ("admin", "pastor") and user_dept:
        rec_dept = (record.get("Departments") or "").strip()
        if rec_dept.lower() != user_dept.lower():
            abort(403)

    if request.method == "POST":
        record["Title"] = request.form.get("Title", "").strip()
        record["First name"] = request.form.get("First name", "").strip()
        record["Last name"] = request.form.get("Last name", "").strip()
        record["Initial"] = request.form.get("Initial", "").strip()
        record["Phone"] = request.form.get("Phone", "").strip()
        record["Departments"] = request.form.get("Departments", "").strip()
        record["Status"] = request.form.get("Status", "Active")
        record["Role"] = request.form.get("Role", "").strip()

        save_volunteers(records)
        return redirect(url_for("volunteers.volunteers_summary_page"))

    csrf_token = generate_csrf()
    tenant_badge = _tenant_slug()

    body_html = f"""
<div class="page-container">
    <h1>Edit Volunteer</h1>
    <p class="subtitle">
      Update volunteer record.
      <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{tenant_badge}</b></span>
    </p>

    <form method="POST" class="form-card">
        <input type="hidden" name="csrf_token" value="{csrf_token}">

        <label>Title</label>
        <input name="Title" value="{record.get('Title','')}" required>

        <label>First name</label>
        <input name="First name" value="{record.get('First name','')}" required>

        <label>Last name</label>
        <input name="Last name" value="{record.get('Last name','')}" required>

        <label>Initial</label>
        <input name="Initial" value="{record.get('Initial','')}">

        <label>Phone</label>
        <input name="Phone" value="{record.get('Phone','')}" placeholder="+1 (506) 123 4567">

        <label>Departments</label>
        <input name="Departments" value="{record.get('Departments','')}" required>

        <label>Status</label>
        <select name="Status">
            <option value="Active" {"selected" if record.get("Status") == "Active" else ""}>Active</option>
            <option value="Inactive" {"selected" if record.get("Status") == "Inactive" else ""}>Inactive</option>
        </select>

        <label>Role</label>
        <input name="Role" value="{record.get('Role','')}">

        <div class="form-actions">
          <button class="btn btn-primary" type="submit">Save changes</button>
          <a class="btn" href="/volunteers/summary">Cancel</a>
        </div>
    </form>
</div>
"""
    return wrap_page("Edit Volunteer – ChurchOps", "volunteers", body_html)


# ---------- DELETE VOLUNTEER ----------
@volunteers_bp.route("/volunteers/delete/<sn>")
@login_required
@permission_required("volunteers", "edit")
def delete_volunteer(sn):
    records = load_volunteers()
    record = next((r for r in records if str(r.get("S/N")) == str(sn)), None)
    if not record:
        return redirect(url_for("volunteers.volunteers_summary_page"))

    # Enforce delete rights by role/department
    role, user_dept = _get_user_role_and_dept()
    if role not in ("admin", "pastor") and user_dept:
        rec_dept = (record.get("Departments") or "").strip()
        if rec_dept.lower() != user_dept.lower():
            abort(403)

    remaining = [r for r in records if str(r.get("S/N")) != str(sn)]

    for i, r in enumerate(remaining, start=1):
        r["S/N"] = str(i)

    save_volunteers(remaining)
    return redirect(url_for("volunteers.volunteers_summary_page"))


# ---------- BULK IMPORT ----------
@volunteers_bp.route("/volunteers/import", methods=["GET", "POST"])
@login_required
@permission_required("volunteers", "edit")
def volunteers_import_page():
    if request.method == "POST":
        file = request.files.get("file")

        if not file:
            flash("No file selected.")
            return redirect(url_for("volunteers.volunteers_import_page"))

        filename = (file.filename or "").lower()
        records = load_volunteers()

        if filename.endswith(".csv"):
            wrapper = TextIOWrapper(file.stream, encoding="utf-8")
            reader = csv.DictReader(wrapper)

            for row in reader:
                new_entry = {
                    "S/N": str(len(records) + 1),
                    "Title": (row.get("Title", "") or "").strip(),
                    "First name": (row.get("First name", "") or "").strip(),
                    "Last name": (row.get("Last name", "") or "").strip(),
                    "Initial": (row.get("Initial", "") or "").strip(),
                    "Phone": (row.get("Phone", "") or "").strip(),
                    "Departments": (row.get("Departments", "") or "").strip(),
                    "Status": (row.get("Status", "Active") or "Active").strip() or "Active",
                    "Role": (row.get("Role", "") or "").strip(),
                }
                if not any(new_entry.get(k, "").strip() for k in ("Title", "First name", "Last name", "Phone", "Departments", "Role")):
                    continue
                records.append(new_entry)

            save_volunteers(records)
            return redirect(url_for("volunteers.volunteers_summary_page"))

        if filename.endswith(".xlsx"):
            if not openpyxl:
                flash("openpyxl is required. Run: pip install openpyxl")
                return redirect(url_for("volunteers.volunteers_import_page"))

            wb = openpyxl.load_workbook(file)
            sheet = wb.active

            rows_iter = list(sheet.iter_rows(values_only=True))
            if not rows_iter:
                flash("Empty Excel file.")
                return redirect(url_for("volunteers.volunteers_import_page"))

            header = [str(c or "").strip() for c in rows_iter[0]]

            for row_vals in rows_iter[1:]:
                mapped = dict(zip(header, row_vals))

                new_entry = {
                    "S/N": str(len(records) + 1),
                    "Title": (mapped.get("Title") or "").strip(),
                    "First name": (mapped.get("First name") or "").strip(),
                    "Last name": (mapped.get("Last name") or "").strip(),
                    "Initial": (mapped.get("Initial") or "").strip(),
                    "Phone": (mapped.get("Phone") or "").strip(),
                    "Departments": (mapped.get("Departments") or "").strip(),
                    "Status": (str(mapped.get("Status") or "Active") or "Active").strip() or "Active",
                    "Role": (mapped.get("Role") or "").strip(),
                }
                if not any(new_entry.get(k, "").strip() for k in ("Title", "First name", "Last name", "Phone", "Departments", "Role")):
                    continue
                records.append(new_entry)

            save_volunteers(records)
            return redirect(url_for("volunteers.volunteers_summary_page"))

        flash("Unsupported file type. Use .csv or .xlsx.")
        return redirect(url_for("volunteers.volunteers_import_page"))

    csrf_token = generate_csrf()
    tenant_badge = _tenant_slug()

    body_html = f"""
<div class="page-container">
    <h1>Bulk Import Volunteers</h1>

    <p class="subtitle">
      Upload a <b>.csv</b> or <b>.xlsx</b> with columns:
      <b>S/N, Title, First name, Last name, Initial, Phone, Departments, Status, Role</b>
      (S/N will be recomputed on import.)
      <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{tenant_badge}</b></span>
    </p>

    <form method="POST" enctype="multipart/form-data" class="form-card">
        <input type="hidden" name="csrf_token" value="{csrf_token}">

        <div class="form-row">
          <label>Choose file</label>
          <input type="file" name="file" required>
        </div>

        <div class="form-actions">
          <button class="btn btn-primary" type="submit">Upload & Import</button>
          <a class="btn" href="/volunteers/summary">Cancel</a>
        </div>
    </form>
</div>
"""
    return wrap_page("Import Volunteers – ChurchOps", "volunteers", body_html)


# ---------- EXPORT ----------
@volunteers_bp.route("/volunteers/export.csv")
@login_required
@permission_required("volunteers", "view")
def volunteers_export_csv():
    return export_csv_response("volunteers")