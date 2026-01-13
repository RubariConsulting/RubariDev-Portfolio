# backend/churchops/routes/expenses.py

from __future__ import annotations

import json
import csv
from io import StringIO, TextIOWrapper
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List

from flask import Blueprint, current_app, g, make_response, redirect, request, url_for
from flask_login import login_required

from churchops.access_control import permission_required
from churchops.services.csv_export import export_csv_response
from churchops.layout import wrap_page
from churchops.i18n import t as _t  # ✅ IMPORTANT: backend must pass lang (or wrap it)

expenses_bp = Blueprint("expenses", __name__)


# ---------- i18n helpers (backend-safe) ----------

def _current_lang() -> str:
    """
    Backend pages are built in Python f-strings, so we must resolve lang here.
    Priority:
      1) request args (?lang=fr)
      2) g.lang / g.locale if set by middleware
      3) cookie "lang" if you set it anywhere
      4) default "en"
    """
    try:
        v = (request.args.get("lang") or "").strip().lower()
        if v in ("en", "fr"):
            return v
    except Exception:
        pass

    try:
        v = (getattr(g, "lang", None) or getattr(g, "locale", None) or "").strip().lower()
        if v in ("en", "fr"):
            return v
    except Exception:
        pass

    try:
        v = (request.cookies.get("lang") or "").strip().lower()
        if v in ("en", "fr"):
            return v
    except Exception:
        pass

    return "en"


def T(key: str) -> str:
    return _t(key, _current_lang())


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
      instance/tenants/<tenant_slug>/expenses_data.json
    Falls back to ./instance if instance_path not available.
    """
    slug = _tenant_slug()

    try:
        base = Path(current_app.instance_path)
    except Exception:
        base = Path(".") / "instance"

    tenant_dir = base / "tenants" / slug
    tenant_dir.mkdir(parents=True, exist_ok=True)

    return tenant_dir / "expenses_data.json"


# ---------- helpers ----------

def load_expenses() -> List[Dict[str, Any]]:
    path = _tenant_data_file()
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_expenses(records: List[Dict[str, Any]]) -> None:
    path = _tenant_data_file()
    with path.open("w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


def _parse_date_from_record(r: Dict[str, Any]) -> date | None:
    raw = r.get("date") or r.get("expense_date") or ""
    if not raw:
        return None
    try:
        s = str(raw).strip()
        if "T" in s:
            s = s.split("T", 1)[0]
        return datetime.fromisoformat(s).date()
    except Exception:
        return None


# ---------- summary dashboard ----------

@expenses_bp.route("/expenses/summary")
@login_required
@permission_required("expenses", "view")
def expenses_summary_page():
    data = load_expenses()

    total_expenses = sum(float(e.get("amount", 0) or 0) for e in data)
    num_records = len(data)

    today = date.today()

    # previous month
    if today.month == 1:
        last_month_year = today.year - 1
        last_month_month = 12
    else:
        last_month_year = today.year
        last_month_month = today.month - 1

    this_month_total = 0.0
    last_month_total = 0.0
    count_this_month = 0

    for r in data:
        amt = float(r.get("amount", 0) or 0)
        d = _parse_date_from_record(r)
        if not d:
            continue

        if d.year == today.year and d.month == today.month:
            this_month_total += amt
            count_this_month += 1

        if d.year == last_month_year and d.month == last_month_month:
            last_month_total += amt

    avg_per_record = total_expenses / num_records if num_records > 0 else 0.0

    entries_rows: List[str] = []
    for e in data:
        date_str = e.get("date") or e.get("expense_date") or ""
        entries_rows.append(
            f"""
            <tr>
                <td>{date_str}</td>
                <td>{e.get("category", "")}</td>
                <td class="numeric">${float(e.get("amount", 0) or 0):,.2f}</td>
                <td>{e.get("note", "")}</td>
            </tr>
            """
        )

    if not entries_rows:
        entries_rows.append(
            f"""
            <tr>
                <td colspan="4" class="empty">{T("No expenses recorded yet.")}</td>
            </tr>
            """
        )

    entries_html = "\n".join(entries_rows)

    tenant_badge = _tenant_slug()

    body_html = f"""
<div class="page-container">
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

    <h1>{T("Expenses")}</h1>
    <p class="subtitle">
        {T("Recorded expenses for the church.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{tenant_badge}</b></span>
    </p>

    <div class="summary-cards summary-cards-3">
        <div class="summary-card summary-card-total">
            <h3>{T("Total expenses (all time)")}</h3>
            <div class="value">${total_expenses:,.2f}</div>
            <div class="muted">{T("All recorded expenses")}</div>
        </div>
        <div class="summary-card">
            <h3>{T("This month")}</h3>
            <div class="value">${this_month_total:,.2f}</div>
            <div class="muted">{T("Based on expense dates")}</div>
        </div>
        <div class="summary-card">
            <h3>{T("Average per record")}</h3>
            <div class="value">${avg_per_record:,.2f}</div>
            <div class="muted">{num_records} {T("records total")}</div>
        </div>
    </div>

    <p class="page-footnote">
        {T("Last month total")}: <strong>${last_month_total:,.2f}</strong>
        &nbsp;•&nbsp;
        {T("Entries this month")}: <strong>{count_this_month}</strong>
    </p>

    <div class="toolbar">
        <a class="btn btn-primary" href="/expenses/form">{T("Enter Expense")}</a>
        <a class="btn" href="/expenses/bulk-import">{T("Bulk import (CSV)")}</a>
        <a class="btn" href="/expenses/export.csv">{T("Export CSV")}</a>
        <a class="btn" href="/expenses/summary">{T("Refresh")}</a>
    </div>

    <h2 onclick="toggleSection('expenses-entries')" style="cursor:pointer;">
        {T("Entries")}
    </h2>
    <div id="expenses-entries">
        <table class="entries-table">
            <thead>
                <tr>
                    <th>{T("Date")}</th>
                    <th>{T("Category")}</th>
                    <th>{T("Amount")}</th>
                    <th>{T("Note")}</th>
                </tr>
            </thead>
            <tbody>
                {entries_html}
            </tbody>
        </table>
    </div>
</div>
"""
    return wrap_page(f"{T('Expenses')} – {T('ChurchOps')}", "expenses", body_html)


# ---------- single-entry form (GET + POST) ----------

@expenses_bp.route("/expenses/form", methods=["GET", "POST"])
@login_required
@permission_required("expenses", "edit")
def expenses_form_page():
    if request.method == "POST":
        records = load_expenses()

        expense_date = request.form.get("date") or date.today().isoformat()
        category = request.form.get("category", "").strip()
        amount_raw = request.form.get("amount") or "0"
        note = request.form.get("note", "").strip()

        try:
            amount = float(amount_raw)
        except Exception:
            amount = 0.0

        records.append(
            {
                "date": expense_date,
                "category": category,
                "amount": amount,
                "note": note,
            }
        )
        save_expenses(records)
        return redirect(url_for("expenses.expenses_summary_page"))

    today = date.today().isoformat()

    body_html = f"""
<div class="page-container">
    <h1>{T("Enter Expense")}</h1>
    <p class="subtitle">
        {T("Record a new church expense.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{_tenant_slug()}</b></span>
    </p>

    <form method="post" class="form-card">
        <div class="form-row">
            <label for="date">{T("Date")}</label>
            <input id="date" name="date" type="date" required value="{today}">
        </div>

        <div class="form-row">
            <label for="category">{T("Category")}</label>
            <input id="category" name="category" type="text"
                   placeholder="Rent, utilities, supplies..." required>
        </div>

        <div class="form-row">
            <label for="amount">{T("Amount (CAD)")}</label>
            <input id="amount" name="amount" type="number" min="0" step="0.01" required>
        </div>

        <div class="form-row">
            <label for="note">{T("Note (optional)")}</label>
            <textarea id="note" name="note" rows="2"></textarea>
        </div>

        <div class="form-actions">
            <button type="submit" class="btn btn-primary">{T("Save expense")}</button>
            <a href="/expenses/summary" class="btn">{T("Cancel")}</a>
        </div>
    </form>
</div>
"""
    return wrap_page(f"{T('Enter Expense')} – {T('ChurchOps')}", "expenses", body_html)


# ---------- bulk import (CSV) ----------

@expenses_bp.route("/expenses/bulk-import", methods=["GET", "POST"])
@login_required
@permission_required("expenses", "edit")
def expenses_bulk_import_page():
    if request.method == "POST":
        file = request.files.get("file")
        if file and file.filename:
            wrapper = TextIOWrapper(file.stream, encoding="utf-8")
            reader = csv.DictReader(wrapper)

            records = load_expenses()

            field_map = {name.lower().strip(): name for name in (reader.fieldnames or [])}

            def get_val(row: Dict[str, Any], *keys: str) -> str:
                for k in keys:
                    src = field_map.get(k)
                    if src and src in row:
                        return (row[src] or "").strip()
                return ""

            for row in reader:
                date_str = get_val(row, "date", "expense_date") or date.today().isoformat()
                category = get_val(row, "category")
                amount_raw = get_val(row, "amount") or "0"
                note = get_val(row, "note", "remarks", "comment")

                if not date_str and not category and not amount_raw and not note:
                    continue

                try:
                    amount = float(amount_raw or "0")
                except Exception:
                    amount = 0.0

                records.append(
                    {
                        "date": date_str,
                        "category": category,
                        "amount": amount,
                        "note": note,
                    }
                )

            save_expenses(records)

        return redirect(url_for("expenses.expenses_summary_page"))

    body_html = f"""
<div class="page-container">
    <h1>{T("Bulk Import Expenses")}</h1>
    <p class="subtitle">
        {T("Upload a CSV file with columns like")}: <strong>date, category, amount, note</strong>.
        <span style="margin-left:10px;font-size:12px;opacity:.7;">Tenant: <b>{_tenant_slug()}</b></span>
    </p>

    <form method="post" enctype="multipart/form-data" class="form-card">
        <div class="form-row">
            <label for="file">{T("CSV file")}</label>
            <input id="file" name="file" type="file" accept=".csv" required>
        </div>

        <div class="form-actions">
            <button type="submit" class="btn btn-primary">{T("Import")}</button>
            <a href="/expenses/summary" class="btn">{T("Cancel")}</a>
        </div>
    </form>
</div>
"""
    return wrap_page(f"{T('Bulk Import Expenses')} – {T('ChurchOps')}", "expenses", body_html)


# ---------- CSV export ----------

@expenses_bp.route("/expenses/export.csv")
@login_required
@permission_required("expenses", "view")
def export_expenses_csv():
    """
    Export expenses as CSV using tenant-scoped storage (same file as the UI).
    """
    records = load_expenses()

    output = StringIO()
    writer = csv.writer(output)

    # Keep CSV headers stable in English for interoperability
    writer.writerow(["Date", "Category", "Amount", "Note"])

    for r in records:
        writer.writerow(
            [
                r.get("date", "") or r.get("expense_date", ""),
                r.get("category", ""),
                r.get("amount", ""),
                r.get("note", ""),
            ]
        )

    csv_data = output.getvalue()
    output.close()

    resp = make_response(csv_data)
    resp.headers["Content-Disposition"] = "attachment; filename=expenses.csv"
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    return resp