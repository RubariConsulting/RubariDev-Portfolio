# backend/churchops/routes/collections.py

from __future__ import annotations

import csv
from datetime import date, datetime
from io import TextIOWrapper
from typing import Any, Dict, List

from flask import Blueprint, g, make_response, redirect, request, url_for
from flask_login import login_required

from churchops.access_control import permission_required
from churchops.i18n import t as _t_core
from churchops.layout import wrap_page

# ✅ tenant storage (multi-tenant context)
try:
    from churchops import tenant_storage as _tenant_storage  # type: ignore
except Exception:
    _tenant_storage = None  # type: ignore


collections_bp = Blueprint("collections", __name__)


# ---------- i18n helper (per-request language via g.lang) ----------

def _t(key: str, default: str | None = None) -> str:
    lang = (getattr(g, "lang", "") or "en").strip().lower()
    val = _t_core(key, lang)
    if val == key and default is not None:
        return default
    return val


# ---------- tenant-scoped storage (tenant_storage-first) ----------

TENANT_KEY_COLLECTIONS = "collections"


def _ts_available() -> bool:
    return _tenant_storage is not None


def _tenant_slug_badge() -> str:
    """
    Display-only slug for UI badge.
    """
    if _ts_available():
        fn = getattr(_tenant_storage, "get_tenant_slug", None)
        if callable(fn):
            try:
                return str(fn()).strip() or "demo"
            except Exception:
                return "demo"
    return "demo"


def load_collections() -> List[Dict[str, Any]]:
    """
    ✅ tenant-first read
    """
    if _ts_available():
        for fn_name in ("read_list", "load_list", "get_list", "read_json_list", "load_json_list"):
            fn = getattr(_tenant_storage, fn_name, None)
            if callable(fn):
                try:
                    data = fn(TENANT_KEY_COLLECTIONS)  # type: ignore[misc]
                    return data if isinstance(data, list) else []
                except Exception:
                    break
    # If tenant_storage isn't available or fails, return empty (no shared-file fallback here on purpose).
    return []


def save_collections(records: List[Dict[str, Any]]) -> None:
    """
    ✅ tenant-first write
    """
    if _ts_available():
        for fn_name in ("write_list", "save_list", "set_list", "save_json_list", "write_json_list"):
            fn = getattr(_tenant_storage, fn_name, None)
            if callable(fn):
                try:
                    fn(TENANT_KEY_COLLECTIONS, records)  # type: ignore[misc]
                    return
                except TypeError:
                    # some APIs may be (records, key)
                    try:
                        fn(records, TENANT_KEY_COLLECTIONS)  # type: ignore[misc]
                        return
                    except Exception:
                        pass
                except Exception:
                    pass
    # If tenant_storage isn't available or fails, do nothing (prevents writing to shared global files by accident).
    return


# ---------- helpers ----------

def _parse_date_from_record(r: Dict[str, Any]) -> date | None:
    raw = r.get("service_date") or r.get("date") or r.get("collection_date") or ""
    if not raw:
        return None
    try:
        s = str(raw).strip()
        if not s:
            return None
        if "T" in s:
            s = s.split("T", 1)[0]
        return datetime.fromisoformat(s).date()
    except Exception:
        return None


# ---------- summary page ----------

@collections_bp.route("/collections/summary")
@login_required
@permission_required("collections", "view")
def collections_summary_page():
    data = load_collections()

    total_collections = sum(float(r.get("amount", 0) or 0) for r in data)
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

    avg_per_record = total_collections / num_records if num_records > 0 else 0.0

    # totals by service type
    totals_by_service: Dict[str, float] = {}
    for r in data:
        service = r.get("service_type", "") or r.get("service", "")
        amount = float(r.get("amount", 0) or 0)
        if not service:
            service = _t("Unspecified")
        totals_by_service[service] = totals_by_service.get(service, 0.0) + amount

    totals_rows = []
    for service, amount in sorted(totals_by_service.items()):
        totals_rows.append(
            f"""
            <tr>
                <td>{service}</td>
                <td class="numeric">${amount:,.2f}</td>
            </tr>
            """
        )

    if not totals_rows:
        totals_rows.append(
            f"""
            <tr>
                <td colspan="2" class="empty">{_t("No collections recorded yet.")}</td>
            </tr>
            """
        )

    totals_html = "\n".join(totals_rows)

    # totals by payment method
    totals_by_payment: Dict[str, float] = {}
    for r in data:
        payment = r.get("payment_method") or r.get("payment_type") or r.get("payment") or ""
        amount = float(r.get("amount", 0) or 0)
        if not payment:
            payment = _t("Unspecified")
        totals_by_payment[payment] = totals_by_payment.get(payment, 0.0) + amount

    payment_rows = []
    for payment, amount in sorted(totals_by_payment.items()):
        payment_rows.append(
            f"""
            <tr>
                <td>{payment}</td>
                <td class="numeric">${amount:,.2f}</td>
            </tr>
            """
        )

    if not payment_rows:
        payment_rows.append(
            f"""
            <tr>
                <td colspan="2" class="empty">{_t("No collections recorded yet.")}</td>
            </tr>
            """
        )

    payment_html = "\n".join(payment_rows)

    # entries table
    entries_rows = []
    for r in data:
        date_str = r.get("date") or r.get("collection_date") or r.get("service_date") or ""
        entries_rows.append(
            f"""
            <tr>
                <td>{date_str}</td>
                <td>{r.get("service_type", "")}</td>
                <td>{r.get("category", "")}</td>
                <td class="numeric">${float(r.get("amount", 0) or 0):,.2f}</td>
                <td>{r.get("note", "")}</td>
            </tr>
            """
        )

    if not entries_rows:
        entries_rows.append(
            f"""
            <tr>
                <td colspan="5" class="empty">{_t("No collections recorded yet.")}</td>
            </tr>
            """
        )

    entries_html = "\n".join(entries_rows)

    tenant_badge = _tenant_slug_badge()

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

    <h1>{_t("Collections")}</h1>
    <p class="subtitle">
        {_t("Offerings, tithes and other income recorded through ChurchOps.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{tenant_badge}</b></span>
    </p>

    <div class="summary-cards summary-cards-3">
        <div class="summary-card summary-card-total">
            <h3>{_t("Total collections (all time)")}</h3>
            <div class="value">${total_collections:,.2f}</div>
            <p class="muted">{_t("All recorded income")}</p>
        </div>
        <div class="summary-card">
            <h3>{_t("This month")}</h3>
            <div class="value">${this_month_total:,.2f}</div>
            <p class="muted">{_t("Based on collection dates")}</p>
        </div>
        <div class="summary-card">
            <h3>{_t("Average per record")}</h3>
            <div class="value">${avg_per_record:,.2f}</div>
            <p class="muted">{_t("{n} record(s) total").format(n=num_records)}</p>
        </div>
    </div>

    <p class="page-footnote">
        {_t("Last month total")}: <strong>${last_month_total:,.2f}</strong>
        &nbsp;•&nbsp;
        {_t("Entries this month")}: <strong>{count_this_month}</strong>
        ({_t("for quick month-to-month comparison").strip(".")}.)
    </p>

    <div class="toolbar">
        <a class="btn btn-primary" href="/collections/form">{_t("Enter collection")}</a>
        <a class="btn" href="/collections/import">{_t("Bulk import (CSV)")}</a>
        <a class="btn" href="/collections/export.csv">{_t("Export CSV")}</a>
        <a class="btn" href="/collections/summary">{_t("Refresh")}</a>
    </div>

    <h2>{_t("Totals by Service Type")}</h2>
    <div class="entries-table-wrapper summary-table-wrapper">
        <table class="entries-table summary-table">
            <thead>
                <tr>
                    <th>{_t("Service type")}</th>
                    <th class="numeric">{_t("Total amount")}</th>
                </tr>
            </thead>
            <tbody>
                {totals_html}
            </tbody>
        </table>
    </div>

    <h2>{_t("Totals by Payment Method")}</h2>
    <div class="entries-table-wrapper summary-table-wrapper">
        <table class="entries-table summary-table">
            <thead>
                <tr>
                    <th>{_t("Payment method")}</th>
                    <th class="numeric">{_t("Total amount")}</th>
                </tr>
            </thead>
            <tbody>
                {payment_html}
            </tbody>
        </table>
    </div>

    <h2 onclick="toggleSection('collections-entries')" style="cursor:pointer;">
        {_t("Entries")}
    </h2>
    <div id="collections-entries">
        <div class="entries-table-wrapper">
            <table class="entries-table">
                <thead>
                    <tr>
                        <th>{_t("Date")}</th>
                        <th>{_t("Service type")}</th>
                        <th>{_t("Category")}</th>
                        <th class="numeric">{_t("Amount")}</th>
                        <th>{_t("Note")}</th>
                    </tr>
                </thead>
                <tbody>
                    {entries_html}
                </tbody>
            </table>
        </div>
    </div>
</div>
"""
    page_title = f"{_t('Collections')} – ChurchOps"
    return wrap_page(page_title, "collections", body_html)


# ---------- single entry form ----------

@collections_bp.route("/collections/form", methods=["GET", "POST"])
@login_required
@permission_required("collections", "edit")
def collections_form():
    if request.method == "POST":
        records = load_collections()

        service_date = request.form.get("service_date") or date.today().isoformat()
        service_type = (request.form.get("service_type") or "").strip()
        category = (request.form.get("category") or "").strip()
        amount_raw = request.form.get("amount") or "0"
        note = (request.form.get("note") or "").strip()

        try:
            amount = float(amount_raw)
        except Exception:
            amount = 0.0

        new_entry = {
            "service_date": service_date,
            "service_type": service_type,
            "category": category,
            "amount": amount,
            "note": note,
        }
        records.append(new_entry)
        save_collections(records)

        return redirect(url_for("collections.collections_summary_page"))

    today = date.today().isoformat()

    body_html = f"""
<div class="page-container">
    <h1>{_t("Enter collection")}</h1>
    <p class="subtitle">
        {_t("Record a single collection for a service.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_slug_badge()}</b></span>
    </p>

    <form class="form-card" method="post">
        <div class="form-row">
            <label for="service_date">{_t("Date")}</label>
            <input type="date" id="service_date" name="service_date" required value="{today}">
        </div>

        <div class="form-row">
            <label for="service_type">{_t("Service type")}</label>
            <input type="text" id="service_type" name="service_type" placeholder="{_t("e.g. Sunday Service")}" required>
        </div>

        <div class="form-row">
            <label for="category">{_t("Category")}</label>
            <input type="text" id="category" name="category" placeholder="{_t("e.g. Tithes, Offering")}" required>
        </div>

        <div class="form-row">
            <label for="amount">{_t("Amount")}</label>
            <input type="number" step="0.01" id="amount" name="amount" required>
        </div>

        <div class="form-row">
            <label for="note">{_t("Note (optional)")}</label>
            <input type="text" id="note" name="note" placeholder="">
        </div>

        <div class="form-actions">
            <button type="submit" class="btn btn-primary">{_t("Save")}</button>
            <a href="/collections/summary" class="btn">{_t("Cancel")}</a>
        </div>
    </form>
</div>
"""
    page_title = f"{_t('Enter collection')} – ChurchOps"
    return wrap_page(page_title, "collections", body_html)


# ---------- CSV export ----------

@collections_bp.route("/collections/export.csv")
@login_required
@permission_required("collections", "view")
def export_collections_csv():
    records = load_collections()

    output_lines = []
    header = [_t("Date"), _t("Service Type"), _t("Category"), _t("Amount"), _t("Note")]
    output_lines.append(",".join(header))

    for r in records:
        row = [
            str(r.get("service_date", "")),
            str(r.get("service_type", "")),
            str(r.get("category", "")),
            str(r.get("amount", "")),
            str(r.get("note", "")),
        ]
        output_lines.append(",".join(v.replace(",", " ") for v in row))

    csv_data = "\n".join(output_lines)
    resp = make_response(csv_data)
    resp.headers["Content-Disposition"] = "attachment; filename=collections.csv"
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    return resp


# ---------- BULK IMPORT (CSV) ----------

@collections_bp.route("/collections/import", methods=["GET", "POST"])
@login_required
@permission_required("collections", "edit")
def collections_import():
    message = ""

    if request.method == "POST":
        file = request.files.get("file")
        if not file or file.filename == "":
            message = _t("Please choose a CSV file to upload.")
        else:
            wrapper = TextIOWrapper(file.stream, encoding="utf-8")
            reader = csv.DictReader(wrapper)

            existing = load_collections()
            imported_count = 0

            field_map = {name.lower().strip(): name for name in reader.fieldnames or []}

            for row in reader:

                def get_val(*keys):
                    for k in keys:
                        src = field_map.get(k)
                        if src and src in row:
                            return (row[src] or "").strip()
                    return ""

                service_date = get_val("date", "service_date")
                service_type = get_val("service type", "service_type")
                category = get_val("category")
                amount_raw = get_val("amount")
                note = get_val("note", "remarks", "comment")

                if not service_date and not amount_raw and not category:
                    continue

                try:
                    amount = float(amount_raw or "0")
                except Exception:
                    amount = 0.0

                new_entry = {
                    "service_date": service_date or date.today().isoformat(),
                    "service_type": service_type,
                    "category": category,
                    "amount": amount,
                    "note": note,
                }
                existing.append(new_entry)
                imported_count += 1

            save_collections(existing)
            message = _t("Imported {n} record(s) successfully.").format(n=imported_count)

    msg_html = f"<p style='color:green; font-size:13px;'>{message}</p>" if message else ""

    body_html = f"""
<div class="page-container">
    <h1>{_t("Bulk import – Collections")}</h1>
    <p class="subtitle">
        {_t("Upload a CSV file to append multiple collection records at once.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_slug_badge()}</b></span>
    </p>

    <div class="page-card">
        <p class="page-footnote">
            {_t("Expected columns (header row, not case-sensitive)")}:
            <strong>{_t("Date")}</strong>, <strong>{_t("Service Type")}</strong>,
            <strong>{_t("Category")}</strong>, <strong>{_t("Amount")}</strong>, <strong>{_t("Note")}</strong>.
        </p>

        {msg_html}

        <form method="post" enctype="multipart/form-data">
            <div class="form-row">
                <label for="file">{_t("CSV file")}</label>
                <input type="file" id="file" name="file" accept=".csv" required>
            </div>
            <div class="form-actions">
                <button type="submit" class="btn btn-primary">{_t("Upload & import")}</button>
                <a href="/collections/summary" class="btn">{_t("Back to collections")}</a>
            </div>
        </form>
    </div>
</div>
"""
    page_title = f"{_t('Import collections (CSV)')} – ChurchOps"
    return wrap_page(page_title, "collections", body_html)