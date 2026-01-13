# backend/churchops/routes/transport.py

from __future__ import annotations

import secrets
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

# Canadian postal code (FSA+LDU), spaces allowed
POSTAL_CODE_RE = re.compile(r"^[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ ]?\d[ABCEGHJ-NPRSTV-Z]\d$", re.IGNORECASE)

from flask import Blueprint, g, redirect, request
from flask_login import current_user, login_required
from markupsafe import escape

from churchops.access_control import permission_required
from churchops.i18n import t as _t_core
from churchops.layout import wrap_page

# ✅ tenant storage (multi-tenant context)
try:
    from churchops import tenant_storage as _tenant_storage  # type: ignore
except Exception:
    _tenant_storage = None  # type: ignore


transport_bp = Blueprint("transport", __name__)


# -----------------------------
# UI helpers (match collections.py)
# -----------------------------
def _toggle_script() -> str:
    return """
    <script>
    function toggleSection(id) {
        var el = document.getElementById(id);
        if (!el) return;
        if (el.style.display === "none") {
            el.style.display = "";
        } else {
            el.style.display = "none";
        }
    }
    </script>
    """


def _tenant_badge() -> str:
    slug = str(getattr(g, "tenant_slug", "") or "").strip()
    return escape(slug) if slug else "-"


def _h(v: Any) -> str:
    return escape("" if v is None else str(v))



def _strip_tags(s: str) -> str:
    # Remove any HTML-like tags from stored strings (defensive against old data)
    return re.sub(r"<[^>]*>", "", (s or "")).strip()


def _abs_url(path: str) -> str:
    s = (path or '').strip()
    if not s:
        return ''
    if s.startswith('http://') or s.startswith('https://'):
        return s
    if not s.startswith('/'):
        s = '/' + s
    try:
        host = request.host_url.rstrip('/')
    except Exception:
        host = ''
    return f'{host}{s}' if host else s


def _tp(tenant_slug: str | None = None) -> str:
    """Return tenant URL prefix (/t/<slug>) or empty string."""
    slug = (tenant_slug or str(getattr(g, "tenant_slug", "") or "")).strip()
    return f"/t/{slug}" if slug else ""


# ---------- i18n helper (per-request language via g.lang) ----------
def _t(key: str, default: str | None = None) -> str:
    lang = (getattr(g, "lang", "") or "en").strip().lower()
    val = _t_core(key, lang)
    if val == key and default is not None:
        return default
    return val


# ---------- tenant-scoped storage keys ----------
TENANT_KEY_TRANSPORT_VEHICLES = "transport_vehicles"
TENANT_KEY_TRANSPORT_REQUESTS = "transport_requests"
TENANT_KEY_TRANSPORT_ALLOCATIONS = "transport_allocations"
TENANT_KEY_TRANSPORT_PLANS = "transport_plans"


def _ts_available() -> bool:
    return _tenant_storage is not None


def _load_list(key: str) -> List[Dict[str, Any]]:
    if _ts_available():
        for fn_name in ("read_list", "load_list", "get_list", "read_json_list", "load_json_list"):
            fn = getattr(_tenant_storage, fn_name, None)
            if callable(fn):
                try:
                    data = fn(key)  # type: ignore[misc]
                    return data if isinstance(data, list) else []
                except Exception:
                    break
    return []


def _save_list(key: str, records: List[Dict[str, Any]]) -> None:
    if _ts_available():
        for fn_name in ("write_list", "save_list", "set_list", "save_json_list", "write_json_list"):
            fn = getattr(_tenant_storage, fn_name, None)
            if callable(fn):
                try:
                    fn(key, records)  # type: ignore[misc]
                    return
                except TypeError:
                    try:
                        fn(records, key)  # type: ignore[misc]
                        return
                    except Exception:
                        pass
                except Exception:
                    pass
    return


# ---------- model helpers (pure JSON/list) ----------
def _now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat()


def _next_id(rows: List[Dict[str, Any]]) -> int:
    m = 0
    for r in rows:
        try:
            m = max(m, int(r.get("id", 0) or 0))
        except Exception:
            continue
    return m + 1


def _parse_dt(v: str) -> Optional[datetime]:
    s = (v or "").strip()
    if not s:
        return None
    try:
        s = s.replace(" ", "T")
        return datetime.fromisoformat(s)
    except Exception:
        return None


def _default_service_dt() -> datetime:
    # next Sunday 10:00 local (best-effort)
    now = datetime.now()
    days_ahead = (6 - now.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    dt = now + timedelta(days=days_ahead)
    return dt.replace(hour=10, minute=0, second=0, microsecond=0)


def _sum_allocated_for_vehicle(service_dt_iso: str, vehicle_id: int) -> int:
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)
    s = 0
    for a in allocs:
        if str(a.get("service_datetime") or "") == service_dt_iso and int(a.get("vehicle_id") or 0) == int(vehicle_id):
            try:
                s += int(a.get("seats", 0) or 0)
            except Exception:
                pass
    return s


def _sum_allocated_for_request(service_dt_iso: str, request_id: int) -> int:
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)
    s = 0
    for a in allocs:
        if str(a.get("service_datetime") or "") == service_dt_iso and int(a.get("request_id") or 0) == int(request_id):
            try:
                s += int(a.get("seats", 0) or 0)
            except Exception:
                pass
    return s


def _recompute_request_status(service_dt_iso: str, request_id: int) -> None:
    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    changed = False
    for r in reqs:
        if int(r.get("id") or 0) != int(request_id):
            continue
        if str(r.get("service_datetime") or "") != service_dt_iso:
            continue

        try:
            party = int(r.get("party_size", 0) or 0)
        except Exception:
            party = 0

        allocated = _sum_allocated_for_request(service_dt_iso, request_id)

        if party <= 0:
            new_status = "new"
        elif allocated <= 0:
            new_status = "new"
        elif allocated < party:
            new_status = "partially_allocated"
        else:
            new_status = "allocated"

        if str(r.get("status") or "new") != new_status:
            r["status"] = new_status
            r["updated_at"] = _now_iso()
            changed = True
        break

    if changed:
        _save_list(TENANT_KEY_TRANSPORT_REQUESTS, reqs)



# -------------------------------------------------------------------
# Plan / notifications (lightweight state)
# -------------------------------------------------------------------

def _load_plans() -> List[Dict[str, Any]]:
    return _load_list(TENANT_KEY_TRANSPORT_PLANS)


def _save_plans(plans: List[Dict[str, Any]]) -> None:
    _save_list(TENANT_KEY_TRANSPORT_PLANS, plans)


def _get_plan(service_dt_iso: str) -> Optional[Dict[str, Any]]:
    dt = (service_dt_iso or "").strip()
    if not dt:
        return None
    for p in _load_plans():
        if str(p.get("service_datetime") or "") == dt:
            return p
    return None


def _upsert_plan(plan: Dict[str, Any]) -> None:
    dt = str(plan.get("service_datetime") or "").strip()
    if not dt:
        return
    plans = _load_plans()
    found = False
    for i, p in enumerate(plans):
        if str(p.get("service_datetime") or "") == dt:
            plans[i] = plan
            found = True
            break
    if not found:
        plans.append(plan)
    _save_plans(plans)


def _ensure_plan(service_dt_iso: str) -> Dict[str, Any]:
    dt = (service_dt_iso or "").strip()
    p = _get_plan(dt)
    if p:
        return p
    p = {
        "service_datetime": dt,
        "status": "draft",  # draft | approved | needs_replan
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "driver_tokens": {},          # vehicle_id -> token
        "driver_ack": {},             # vehicle_id -> {status, at}
        "notify": {},                 # vehicle_id -> {sent_at, channel}
        "replan_needed": False,
    }
    _upsert_plan(p)

def _resolve_driver_token(token: str) -> Optional[tuple[str, int]]:
    tok = (token or '').strip()
    if not tok:
        return None
    for p in _load_plans():
        dt = str(p.get('service_datetime') or '').strip()
        toks = p.get('driver_tokens') or {}
        if not dt or not isinstance(toks, dict):
            continue
        for vid_str, t in toks.items():
            if str(t or '').strip() == tok:
                try:
                    vid = int(str(vid_str))
                except Exception:
                    continue
                if vid > 0:
                    return dt, vid
    return None

    return p


def _ensure_driver_token(plan: Dict[str, Any], vehicle_id: int) -> str:
    toks = plan.get("driver_tokens") or {}
    if not isinstance(toks, dict):
        toks = {}
    k = str(int(vehicle_id))
    tok = str(toks.get(k) or "").strip()
    if not tok:
        tok = secrets.token_urlsafe(16)
        toks[k] = tok
        plan["driver_tokens"] = toks
        plan["updated_at"] = _now_iso()
    return tok


def _set_driver_ack(plan: Dict[str, Any], vehicle_id: int, status: str) -> None:
    ack = plan.get("driver_ack") or {}
    if not isinstance(ack, dict):
        ack = {}
    k = str(int(vehicle_id))
    ack[k] = {"status": status, "at": _now_iso()}
    plan["driver_ack"] = ack
    if status == "declined":
        plan["replan_needed"] = True
        if str(plan.get("status") or "") == "approved":
            plan["status"] = "needs_replan"
    plan["updated_at"] = _now_iso()
    _upsert_plan(plan)


def _plan_pill(status: str) -> str:
    s = (status or "draft").strip().lower()
    label = {
        "draft": _t("Draft"),
        "approved": _t("Approved"),
        "needs_replan": _t("Needs replan"),
    }.get(s, _h(s))
    return f'<span class="pill">{label}</span>'


# -------------------------------------------------------------------
# Public: request a ride
# -------------------------------------------------------------------
@transport_bp.route("/t/<tenant_slug>/transport/request", methods=["GET"])
def public_transport_request_form(tenant_slug: str):
    dt = _default_service_dt()

    body_html = f"""
<div class="page-container">
    {_toggle_script()}

    <h1>{_t("Request a ride")}</h1>
    <p class="subtitle">
        {_t("Request a ride to church for service.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
        <a class="btn btn-sm" style="margin-left:10px;" href="/t/{tenant_slug}/transport/request/qr">{_t("QR code")}</a>
</p>

    <form class="form-card" method="post" action="/t/{_h(tenant_slug)}/transport/request">
        <div class="form-row">
            <label>{_t("Service date & time")}</label>
            <input type="datetime-local" name="service_datetime" value="{dt.strftime('%Y-%m-%dT%H:%M')}" required>
        </div>

        <div class="form-row">
            <label>{_t("Service name")}</label>
            <input type="text" name="service_label" placeholder="{_t("e.g. Sunday Service")}">
        </div>

        <div class="form-row">
            <label>{_t("Full name")}</label>
            <input type="text" name="requester_name" required>
        </div>

        <div class="form-row">
            <label>{_t("Phone number")}</label>
            <input type="text" name="phone" required>
        </div>

        <div class="form-row">
            <label>{_t("Email")}</label>
            <input type="email" name="email" placeholder="{_t("optional")}">
        </div>

        <div class="form-row">
            <label>{_t("Number of passengers")}</label>
            <input type="number" name="party_size" min="1" max="20" value="1" required>
        </div>

        <div class="form-row">
            <label>{_t("Postal code")}</label>
            <input type="text" name="postal_code" placeholder="{_t("e.g., E2J 1Y7")}" required>
            <div class="muted" style="margin-top:6px;">{_t("Helps us match you with a nearby driver.")}</div>
        </div>

        <div class="form-row">
            <label>{_t("Pickup address")}</label>
            <textarea name="pickup_address" rows="3" required></textarea>
        </div>

        <div class="form-row">
            <label>{_t("Pickup notes")}</label>
            <textarea name="pickup_notes" rows="2" placeholder="{_t("optional")}"></textarea>
        </div>

        <div class="form-actions">
            <button type="submit" class="btn btn-primary">{_t("Submit request")}</button>
        </div>
    </form>

    <p class="page-footnote muted">
        {_t("Note: A volunteer will reach out to you.")}
    </p>
</div>
"""
    return wrap_page(f"{_t('Transport request')} – ChurchOps", "transport", body_html)


@transport_bp.route("/t/<tenant_slug>/transport/request", methods=["POST"])
def public_transport_request_submit(tenant_slug: str):
    service_dt = _parse_dt(request.form.get("service_datetime", ""))
    if not service_dt:
        body_html = f"""
<div class="page-container">
    <div class="page-card">
        <h2>{_t("Invalid service date/time.")}</h2>
        <div class="toolbar">
            <a class="btn btn-primary" href="/t/{_h(tenant_slug)}/transport/request">{_t("Back")}</a>
        </div>
    </div>
</div>
"""
        return wrap_page(f"{_t('Transport request')} – ChurchOps", "transport", body_html)

    requester_name = (request.form.get("requester_name") or "").strip()
    phone = (request.form.get("phone") or "").strip()
    email = (request.form.get("email") or "").strip()
    postal_code_raw = (request.form.get("postal_code") or "").strip()
    postal_code = re.sub(r"\s+", "", postal_code_raw).upper()
    postal_fsa = postal_code[:3] if len(postal_code) >= 3 else ""
    service_label = (request.form.get("service_label") or "").strip()
    pickup_address = (request.form.get("pickup_address") or "").strip()
    pickup_notes = (request.form.get("pickup_notes") or "").strip()

    try:
        party_size = int(str(request.form.get("party_size", "1")).strip())
    except Exception:
        party_size = 1

    if not requester_name or not phone or not postal_code or not pickup_address:
        body_html = f"""
<div class="page-container">
    <div class="page-card">
        <h2>{_t("Missing required fields.")}</h2>
        <p class="muted">{_t("Please fill your name, phone number and pickup address.")}</p>
        <div class="toolbar">
            <a class="btn btn-primary" href="/t/{_h(tenant_slug)}/transport/request">{_t("Back")}</a>
        </div>
    </div>
</div>
"""
        return wrap_page(f"{_t('Transport request')} – ChurchOps", "transport", body_html)

    if not POSTAL_CODE_RE.match(postal_code):
        body_html = f"""
<div class="page-container">
    <div class="page-card">
        <h2>{_t("Invalid postal code.")}</h2>
        <p class="muted">{_t("Please enter a valid Canadian postal code (e.g., E2J 1Y7).")}</p>
        <div class="toolbar">
            <a class="btn btn-primary" href="/t/{_h(tenant_slug)}/transport/request">{_t("Back")}</a>
        </div>
    </div>
</div>
"""
        return wrap_page(f"{_t('Transport request')} – ChurchOps", "transport", body_html)

    if party_size < 1 or party_size > 50:
        body_html = f"""
<div class="page-container">
    <div class="page-card">
        <h2>{_t("Invalid passenger count.")}</h2>
        <div class="toolbar">
            <a class="btn btn-primary" href="/t/{_h(tenant_slug)}/transport/request">{_t("Back")}</a>
        </div>
    </div>
</div>
"""
        return wrap_page(f"{_t('Transport request')} – ChurchOps", "transport", body_html)

    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    req_id = _next_id(reqs)
    token = secrets.token_urlsafe(24)

    rec: Dict[str, Any] = {
        "id": req_id,
        "token": token,
        "service_datetime": service_dt.replace(microsecond=0).isoformat(),
        "service_label": service_label,
        "requester_name": requester_name,
        "phone": phone,
        "email": email,
        "postal_code": postal_code,
        "postal_fsa": postal_fsa,
        "party_size": party_size,
        "pickup_address": pickup_address,
        "pickup_notes": pickup_notes,
        "status": "new",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    reqs.append(rec)
    _save_list(TENANT_KEY_TRANSPORT_REQUESTS, reqs)

    return redirect(f"/t/{tenant_slug}/transport/thanks?token={token}")


@transport_bp.route("/t/<tenant_slug>/transport/thanks", methods=["GET"])
def public_transport_thanks(tenant_slug: str):
    token = (request.args.get("token") or "").strip()
    status_link = f"/t/{tenant_slug}/transport/status/{token}" if token else f"/t/{tenant_slug}/transport/request"

    body_html = f"""
<div class="page-container">
    <div class="page-card">
        <h1>{_t("Request received")}</h1>
        <p class="subtitle">{_t("We have received your request. We will contact you to confirm the ride.")}</p>

        <div class="toolbar">
            <a class="btn btn-primary" href="{_h(status_link)}">{_t("Check request status")}</a>
            <a class="btn" href="/t/{_h(tenant_slug)}/transport/request">{_t("Submit another request")}</a>
        </div>
    </div>
</div>
"""
    return wrap_page(f"{_t('Transport request')} – ChurchOps", "transport", body_html)


@transport_bp.route("/t/<tenant_slug>/transport/status/<token>", methods=["GET"])
def public_transport_status(tenant_slug: str, token: str):
    token = (token or "").strip()
    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)

    found: Optional[Dict[str, Any]] = None
    for r in reqs:
        if str(r.get("token") or "") == token:
            found = r
            break

    if not found:
        body_html = f"""
<div class="page-container">
    <div class="page-card">
        <h1>{_t("Ride request status")}</h1>
        <p class="subtitle">{_t("Request not found.")}</p>
        <div class="toolbar">
            <a class="btn btn-primary" href="/t/{_h(tenant_slug)}/transport/request">{_t("Back")}</a>
        </div>
    </div>
</div>
"""
        return wrap_page(f"{_t('Transport status')} – ChurchOps", "transport", body_html)

    service_label = _h(found.get("service_label") or _t("Service"))
    service_dt = _h(found.get("service_datetime"))
    party_size = _h(found.get("party_size"))
    status = _h(found.get("status"))

    body_html = f"""
<div class="page-container">
    <h1>{_t("Ride request status")}</h1>
    <p class="subtitle">
        {_t("Your request details")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
    </p>

    <div class="entries-table-wrapper summary-table-wrapper">
        <table class="entries-table summary-table">
            <tbody>
                <tr><th style="text-align:left;">{_t("Service")}</th><td>{service_label}</td></tr>
                <tr><th style="text-align:left;">{_t("Date/time")}</th><td>{service_dt}</td></tr>
                <tr><th style="text-align:left;">{_t("Passengers")}</th><td>{party_size}</td></tr>
                <tr><th style="text-align:left;">{_t("Status")}</th><td><span class="value">{status}</span></td></tr>
            </tbody>
        </table>
    </div>

    <div class="toolbar">
        <a class="btn btn-primary" href="/t/{_h(tenant_slug)}/transport/request">{_t("Back")}</a>
    </div>
</div>
"""
    return wrap_page(f"{_t('Transport status')} – ChurchOps", "transport", body_html)


# -------------------------------------------------------------------
# Driver: register vehicles
# -------------------------------------------------------------------
@transport_bp.route("/t/<tenant_slug>/transport/driver/vehicles", methods=["GET"])
@transport_bp.route("/transport/driver/vehicles", methods=["GET"])
@login_required
def driver_vehicles_page(tenant_slug: str | None = None):
    base = _tp(tenant_slug)
    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    mine = [v for v in vehicles if int(v.get("driver_user_id") or 0) == int(current_user.id)]

    rows: List[str] = []
    for v in mine:
        vid = int(v.get("id") or 0)
        status = _t("Active") if bool(v.get("active", True)) else _t("Inactive")
        details = f"{_h(v.get('make',''))} {_h(v.get('model',''))} {_h(v.get('color',''))}".strip()
        rows.append(
            f"""
            <tr>
                <td>{_h(v.get('label',''))}</td>
                <td class="muted">{details or "-"}</td>
                <td class="numeric">{_h(v.get('seat_capacity',0))}</td>
                <td><span class="value">{_h(status)}</span></td>
                <td>
                    <a href="{base}/transport/driver/vehicles/{vid}/edit">{_t("Edit")}</a>
                    &nbsp;·&nbsp;
                    <form method="post" action="{base}/transport/driver/vehicles/{vid}/toggle" style="display:inline;">
                        <button type="submit" class="btn">{_t("Toggle")}</button>
                    </form>
                </td>
            </tr>
            """
        )
    if not rows:
        rows.append(f"""<tr><td colspan="5" class="empty">{_t("No vehicles yet.")}</td></tr>""")

    rows_html = "\n".join(rows)

    body_html = f"""
<div class="page-container">
    {_toggle_script()}

    <h1>{_t("Transport")} – {_t("Driver")}</h1>
    <p class="subtitle">
        {_t("Register your vehicle so the HOD can allocate passengers.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
    </p>

    <div class="toolbar">
        <a class="btn" href="{base}/transport/summary">{_t("Transport Summary")}</a>
        <a class="btn btn-primary" href="javascript:void(0)" onclick="toggleSection('transport-vehicle-add')">{_t("Register a vehicle")}</a>
    </div>

    <h2 onclick="toggleSection('transport-vehicles')" style="cursor:pointer;">{_t("My Vehicles")}</h2>
    <div id="transport-vehicles">
        <div class="entries-table-wrapper">
            <table class="entries-table">
                <thead>
                    <tr>
                        <th>{_t("Label")}</th>
                        <th>{_t("Details")}</th>
                        <th class="numeric">{_t("Seats")}</th>
                        <th>{_t("Status")}</th>
                        <th>{_t("Actions")}</th>
                    </tr>
                </thead>
                <tbody>
                    {rows_html}
                </tbody>
            </table>
        </div>
    </div>

    <h2 onclick="toggleSection('transport-vehicle-add')" style="cursor:pointer;">{_t("Register a Vehicle")}</h2>
    <div id="transport-vehicle-add" style="display:none;">
        <form class="form-card" method="post" action="{base}/transport/driver/vehicles/add">
            <div class="form-row">
                <label>{_t("Label")}</label>
                <input type="text" name="label" placeholder="{_t("e.g. My car")}" required>
            </div>

            <div class="form-row">
                <label>{_t("Seat capacity")}</label>
                <input type="number" name="seat_capacity" min="1" max="20" value="4" required>
            </div>

            <div class="form-row">
                <label>{_t("Make")}</label>
                <input type="text" name="make" placeholder="{_t("optional")}">
            </div>

            <div class="form-row">
                <label>{_t("Model")}</label>
                <input type="text" name="model" placeholder="{_t("optional")}">
            </div>

            <div class="form-row">
                <label>{_t("Color")}</label>
                <input type="text" name="color" placeholder="{_t("optional")}">
            </div>

            <div class="form-row">
                <label>{_t("Driver phone (optional)")}</label>
                <input type="text" name="driver_phone" placeholder="{_t('+1 506...')}">
            </div>

            <div class="form-row">
                <label>{_t("Driver email (optional)")}</label>
                <input type="email" name="driver_email" placeholder="{_t('name@example.com')}">
            </div>

            <div class="form-actions">
                <button type="submit" class="btn btn-primary">{_t("Save vehicle")}</button>
            </div>
        </form>
    </div>

    <p class="page-footnote muted">
        {_t("Tip: Keep your seat capacity accurate so allocations do not exceed your vehicle limits.")}
    </p>
</div>
"""
    return wrap_page(f"{_t('Driver vehicles')} – ChurchOps", "transport", body_html)


@transport_bp.route("/t/<tenant_slug>/transport/driver/vehicles/add", methods=["POST"])
@transport_bp.route("/transport/driver/vehicles/add", methods=["POST"])
@login_required
def driver_vehicle_add(tenant_slug: str | None = None):
    label = (request.form.get("label") or "").strip()
    try:
        seat_capacity = int(str(request.form.get("seat_capacity", "4")).strip())
    except Exception:
        seat_capacity = 4

    make = (request.form.get("make") or "").strip()
    model = (request.form.get("model") or "").strip()
    color = (request.form.get("color") or "").strip()
    driver_phone = (request.form.get("driver_phone") or "").strip()
    driver_email = (request.form.get("driver_email") or "").strip()

    if not label:
        return redirect(f"{_tp(tenant_slug)}/transport/driver/vehicles")
    if seat_capacity < 1 or seat_capacity > 50:
        return redirect(f"{_tp(tenant_slug)}/transport/driver/vehicles")

    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    vid = _next_id(vehicles)

    vehicles.append(
        {
            "id": vid,
            "driver_user_id": int(current_user.id),
            "driver_name": getattr(current_user, "username", "") or "",
            "label": label,
            "make": make,
            "model": model,
            "color": color,
            "driver_phone": driver_phone,
            "driver_email": driver_email,
            "seat_capacity": seat_capacity,
            "active": True,
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        }
    )
    _save_list(TENANT_KEY_TRANSPORT_VEHICLES, vehicles)
    return redirect(f"{_tp(tenant_slug)}/transport/driver/vehicles")


@transport_bp.route("/t/<tenant_slug>/transport/driver/vehicles/<int:vehicle_id>/toggle", methods=["POST"])
@transport_bp.route("/transport/driver/vehicles/<int:vehicle_id>/toggle", methods=["POST"])
@login_required
def driver_vehicle_toggle(vehicle_id: int, tenant_slug: str | None = None):
    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    changed = False
    for v in vehicles:
        if int(v.get("id") or 0) != int(vehicle_id):
            continue
        if int(v.get("driver_user_id") or 0) != int(current_user.id):
            break
        v["active"] = not bool(v.get("active", True))
        v["updated_at"] = _now_iso()
        changed = True
        break
    if changed:
        _save_list(TENANT_KEY_TRANSPORT_VEHICLES, vehicles)
    return redirect(f"{_tp(tenant_slug)}/transport/driver/vehicles")


@transport_bp.route("/t/<tenant_slug>/transport/driver/vehicles/<int:vehicle_id>/edit", methods=["GET", "POST"])
@transport_bp.route("/transport/driver/vehicles/<int:vehicle_id>/edit", methods=["GET", "POST"])
@login_required
def driver_vehicle_edit(vehicle_id: int, tenant_slug: str | None = None):
    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    target: Optional[Dict[str, Any]] = None
    for v in vehicles:
        if int(v.get("id") or 0) == int(vehicle_id) and int(v.get("driver_user_id") or 0) == int(current_user.id):
            target = v
            break

    if not target:
        return redirect(f"{_tp(tenant_slug)}/transport/driver/vehicles")

    if request.method == "POST":
        label = (request.form.get("label") or "").strip()
        try:
            seat_capacity = int(str(request.form.get("seat_capacity", str(target.get("seat_capacity", 4)))).strip())
        except Exception:
            seat_capacity = int(target.get("seat_capacity", 4) or 4)

        make = (request.form.get("make") or "").strip()
        model = (request.form.get("model") or "").strip()
        color = (request.form.get("color") or "").strip()
        driver_phone = (request.form.get("driver_phone") or "").strip()
        driver_email = (request.form.get("driver_email") or "").strip()

        if label and 1 <= seat_capacity <= 50:
            target["label"] = label
            target["seat_capacity"] = seat_capacity
            target["make"] = make
            target["model"] = model
            target["color"] = color
            target["driver_phone"] = driver_phone
            target["driver_email"] = driver_email
            target["updated_at"] = _now_iso()
            _save_list(TENANT_KEY_TRANSPORT_VEHICLES, vehicles)

        return redirect(f"{_tp(tenant_slug)}/transport/driver/vehicles")

    base = _tp(tenant_slug)
    body_html = f"""
<div class="page-container">
    <h1>{_t("Edit vehicle")}</h1>
    <p class="subtitle">
        {_t("Update your vehicle details.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
    </p>

    <form class="form-card" method="post">
        <div class="form-row">
            <label>{_t("Label")}</label>
            <input type="text" name="label" value="{_h(target.get('label',''))}" required>
        </div>

        <div class="form-row">
            <label>{_t("Seat capacity")}</label>
            <input type="number" name="seat_capacity" min="1" max="20" value="{_h(target.get('seat_capacity',4))}" required>
        </div>

        <div class="form-row">
            <label>{_t("Make")}</label>
            <input type="text" name="make" value="{_h(target.get('make',''))}" placeholder="{_t("optional")}">
        </div>

        <div class="form-row">
            <label>{_t("Model")}</label>
            <input type="text" name="model" value="{_h(target.get('model',''))}" placeholder="{_t("optional")}">
        </div>

        <div class="form-row">
            <label>{_t("Color")}</label>
            <input type="text" name="color" value="{_h(target.get('color',''))}" placeholder="{_t("optional")}">
        </div>

        <div class="form-row">
            <label>{_t("Driver phone (optional)")}</label>
            <input type="text" name="driver_phone" value="{_h(target.get('driver_phone',''))}" placeholder="{_t("+1 506...")}">
        </div>

        <div class="form-row">
            <label>{_t("Driver email (optional)")}</label>
            <input type="email" name="driver_email" value="{_h(target.get('driver_email',''))}" placeholder="{_t("optional")}">
        </div>

        <div class="form-actions">
            <button type="submit" class="btn btn-primary">{_t("Save")}</button>
            <a class="btn" href="{base}/transport/driver/vehicles">{_t("Cancel")}</a>
        </div>
    </form>
</div>
"""
    return wrap_page(f"{_t('Edit vehicle')} – ChurchOps", "transport", body_html)


# -------------------------------------------------------------------
# HOD / Admin: allocate passengers to vehicles
# -------------------------------------------------------------------
@transport_bp.route("/t/<tenant_slug>/transport/summary", methods=["GET"])
@transport_bp.route("/transport/summary", methods=["GET"])
@login_required
@permission_required("transport", "view")
def transport_summary_page(tenant_slug: str | None = None):
    base = _tp(tenant_slug)
    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)
    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)

    buckets: Dict[str, Dict[str, Any]] = {}
    for r in reqs:
        dt = str(r.get("service_datetime") or "")
        if not dt:
            continue
        b = buckets.setdefault(
            dt,
            {"service_datetime": dt, "label": r.get("service_label") or "", "req_count": 0, "pax": 0},
        )
        b["req_count"] += 1
        try:
            b["pax"] += int(r.get("party_size", 0) or 0)
        except Exception:
            pass

    active_seats_total = 0
    for v in vehicles:
        if bool(v.get("active", True)):
            try:
                active_seats_total += int(v.get("seat_capacity", 0) or 0)
            except Exception:
                pass

    total_requests = 0
    total_pax = 0
    total_allocated = 0

    for dt, b in buckets.items():
        allocated = 0
        for a in allocs:
            if str(a.get("service_datetime") or "") == dt:
                try:
                    allocated += int(a.get("seats", 0) or 0)
                except Exception:
                    pass
        b["allocated"] = allocated
        b["seat_total"] = active_seats_total
        b["seat_remaining"] = max(active_seats_total - allocated, 0)

        total_requests += int(b.get("req_count", 0) or 0)
        total_pax += int(b.get("pax", 0) or 0)
        total_allocated += int(b.get("allocated", 0) or 0)

    rows = sorted(buckets.values(), key=lambda x: str(x.get("service_datetime") or ""))

    table_rows: List[str] = []
    for b in rows:
        dt = str(b.get("service_datetime") or "")
        dt_q = quote_plus(dt)
        table_rows.append(
            f"""
            <tr>
                <td>{_h(dt)}</td>
                <td class="muted">{_h(b.get('label',''))}</td>
                <td class="numeric">{_h(b.get('req_count',0))}</td>
                <td class="numeric">{_h(b.get('pax',0))}</td>
                <td class="numeric">{_h(b.get('allocated',0))}</td>
                <td class="numeric">{_h(b.get('seat_remaining',0))}</td>
                <td><a href="{base}/transport/plan?dt={_h(dt_q)}">{_t("Plan")}</a> <span class="muted">·</span> <a href="{base}/transport/notify?dt={_h(dt_q)}">{_t("Notify")}</a> <span class="muted">·</span> <a href="{base}/transport/manifest?dt={_h(dt_q)}">{_t("Manifest")}</a></td>
            </tr>
            """
        )

    if not table_rows:
        table_rows.append(f"""<tr><td colspan="7" class="empty">{_t("No transport requests yet.")}</td></tr>""")

# Quick links for HOD convenience (next upcoming service, best-effort)
    next_dt_for_actions = ""
    try:
        now_local = datetime.now()
        for b in rows:
            _dt = str(b.get("service_datetime") or "")
            d = _parse_dt(_dt)
            if d and d >= (now_local - timedelta(hours=1)):
                next_dt_for_actions = _dt
                break
        if not next_dt_for_actions and rows:
            next_dt_for_actions = str(rows[0].get("service_datetime") or "")
    except Exception:
        next_dt_for_actions = str(rows[0].get("service_datetime") or "") if rows else ""

    next_dt_q = quote_plus(next_dt_for_actions) if next_dt_for_actions else ""

    request_btn = (
        f'<a class="btn" href="{base}/transport/request">{_t("Public request form")}</a>' if base else ""
    )
    qr_btn = (
        f'<a class="btn" href="{base}/transport/request/qr">{_t("QR code")}</a>' if base else ""
    )
    notify_btn = (
        f'<a class="btn" href="{base}/transport/notify?dt={next_dt_q}">{_t("Notify drivers")}</a>' if next_dt_q else ""
    )
    manifest_btn = (
        f'<a class="btn" href="{base}/transport/manifest?dt={next_dt_q}">{_t("Full manifest")}</a>' if next_dt_q else ""
    )

    body_html = f"""
<div class="page-container">
    {_toggle_script()}

    <h1>{_t("Transport")}</h1>
    <p class="subtitle">
        {_t("Manage ride requests and allocate passengers to volunteer drivers.")}
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
    </p>

    <div class="summary-cards summary-cards-3">
        <div class="summary-card summary-card-total">
            <h3>{_t("Total requests")}</h3>
            <div class="value">{total_requests}</div>
            <p class="muted">{_t("All services")}</p>
        </div>
        <div class="summary-card">
            <h3>{_t("Passengers")}</h3>
            <div class="value">{total_pax}</div>
            <p class="muted">{_t("Requested seats")}</p>
        </div>
        <div class="summary-card">
            <h3>{_t("Allocated")}</h3>
            <div class="value">{total_allocated}</div>
            <p class="muted">{_t("Seats assigned")}</p>
        </div>
    </div>

    <div class="toolbar">
        <a class="btn btn-primary" href="{base}/transport/summary">{_t("Refresh")}</a>
        <a class="btn" href="{base}/transport/driver/vehicles">{_t("Driver vehicles")}</a>
        {request_btn}
        {qr_btn}
        {notify_btn}
        {manifest_btn}
    </div>

    <h2 onclick="toggleSection('transport-services')" style="cursor:pointer;">{_t("Services")}</h2>
    <div id="transport-services">
        <div class="entries-table-wrapper">
            <table class="entries-table">
                <thead>
                    <tr>
                        <th>{_t("Service date/time")}</th>
                        <th>{_t("Label")}</th>
                        <th class="numeric">{_t("Requests")}</th>
                        <th class="numeric">{_t("Passengers")}</th>
                        <th class="numeric">{_t("Allocated")}</th>
                        <th class="numeric">{_t("Seat remaining")}</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {''.join(table_rows)}
                </tbody>
            </table>
        </div>
    </div>
</div>
"""
    return wrap_page(f"{_t('Transport')} – ChurchOps", "transport", body_html)


@transport_bp.route("/t/<tenant_slug>/transport/plan", methods=["GET"])
@transport_bp.route("/transport/plan", methods=["GET"])
@login_required
@permission_required("transport", "edit")
def transport_plan_page(tenant_slug: str | None = None):
    base = _tp(tenant_slug)
    service_dt_iso = (request.args.get("dt") or "").strip()
    if not service_dt_iso:
        return redirect(f"{_tp(tenant_slug)}/transport/summary")

    dt_q = quote_plus(service_dt_iso)

    plan = _ensure_plan(service_dt_iso)
    plan_status = str(plan.get("status") or "draft")
    replan_needed = bool(plan.get("replan_needed", False))
    ack_map = plan.get("driver_ack") or {}
    ack_confirmed = 0
    ack_declined = 0
    if isinstance(ack_map, dict):
        for v in ack_map.values():
            st = str((v or {}).get("status") or "").lower()
            if st == "confirmed":
                ack_confirmed += 1
            elif st == "declined":
                ack_declined += 1

    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)

    service_reqs = [r for r in reqs if str(r.get("service_datetime") or "") == service_dt_iso]
    active_vehicles = [v for v in vehicles if bool(v.get("active", True))]
    service_allocs = [a for a in allocs if str(a.get("service_datetime") or "") == service_dt_iso]

    for r in service_reqs:
        _recompute_request_status(service_dt_iso, int(r.get("id") or 0))

    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    service_reqs = [r for r in reqs if str(r.get("service_datetime") or "") == service_dt_iso]

    req_opts: List[str] = []
    for r in service_reqs:
        rid = int(r.get("id") or 0)
        try:
            party = int(r.get("party_size", 0) or 0)
        except Exception:
            party = 0
        allocated = _sum_allocated_for_request(service_dt_iso, rid)
        remaining = max(party - allocated, 0)
        fsa = str(r.get('postal_fsa') or '')
        fsa_lbl = f" · {_h(fsa)}" if fsa else ""
        req_opts.append(f"<option value='{rid}'>{_h(r.get('requester_name',''))}{fsa_lbl} (need {remaining})</option>")

    veh_opts: List[str] = []
    for v in active_vehicles:
        vid = int(v.get("id") or 0)
        cap = int(v.get("seat_capacity", 0) or 0)
        used = _sum_allocated_for_vehicle(service_dt_iso, vid)
        remaining = max(cap - used, 0)
        driver = v.get("driver_name") or v.get("driver_user_id") or ""
        veh_opts.append(f"<option value='{vid}'>{_h(v.get('label',''))} ({_h(driver)} · rem {remaining})</option>")

    v_by_id = {int(v.get("id") or 0): v for v in vehicles}
    r_by_id = {int(r.get("id") or 0): r for r in reqs}

    alloc_rows: List[str] = []
    for a in service_allocs:
        aid = int(a.get("id") or 0)
        vid = int(a.get("vehicle_id") or 0)
        rid = int(a.get("request_id") or 0)
        v = v_by_id.get(vid, {})
        r = r_by_id.get(rid, {})
        alloc_rows.append(
            f"""
            <tr>
                <td>{_h(v.get('label',''))}</td>
                <td class="muted">{_h(v.get('driver_name',''))}</td>
                <td>{_h(r.get('requester_name',''))}</td>
                <td class="numeric">{_h(a.get('seats',0))}</td>
                <td>
                    <form method="post" action="{base}/transport/allocations/{aid}/delete?dt={_h(service_dt_iso)}" style="display:inline;">
                        <button type="submit" class="btn">{_t("Remove")}</button>
                    </form>
                </td>
            </tr>
            """
        )
    if not alloc_rows:
        alloc_rows.append(f"""<tr><td colspan="5" class="empty">{_t("No allocations yet.")}</td></tr>""")

    req_rows: List[str] = []
    for r in service_reqs:
        rid = int(r.get("id") or 0)
        try:
            party = int(r.get("party_size", 0) or 0)
        except Exception:
            party = 0
        allocated = _sum_allocated_for_request(service_dt_iso, rid)
        remaining = max(party - allocated, 0)
        req_rows.append(
            f"""
            <tr>
                <td>{_h(r.get('requester_name',''))}<div class="muted">{_h(r.get('phone',''))}</div></td>
                <td class="numeric">{party}</td>
                <td class="numeric">{allocated}</td>
                <td class="numeric">{remaining}</td>
                <td class="muted">{(_h(r.get('postal_fsa','')) + " · ") if r.get('postal_fsa') else ""}{_h(r.get('pickup_address',''))}</td>
                <td>{_h(r.get('status',''))}</td>
            </tr>
            """
        )
    if not req_rows:
        req_rows.append(f"""<tr><td colspan="6" class="empty">{_t("No requests for this service.")}</td></tr>""")

    body_html = f"""
<div class="page-container">
    {_toggle_script()}

    <h1>{_t("Trip Planner")}</h1>
    <p class="subtitle">
        {_t("Service date/time")}: <b>{_h(service_dt_iso)}</b>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Plan")}: {_plan_pill(plan_status)}</span>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Driver acks")}: <b>{ack_confirmed}</b> ✓, <b>{ack_declined}</b> ✕</span>
    </p>

    <div class="toolbar">
        <a class="btn" href="{base}/transport/summary">{_t("Back to summary")}</a>
        <a class="btn" href="{base}/transport/driver/vehicles">{_t("Driver vehicles")}</a>

        <form method="post" action="{base}/transport/plan/auto_assign?dt={dt_q}" style="display:inline;">
            <button type="submit" class="btn btn-primary">{_t("Auto-Assign (Draft)")}</button>
        </form>

        <form method="post" action="{base}/transport/plan/approve?dt={dt_q}" style="display:inline;">
            <button type="submit" class="btn">{_t("Approve Plan")}</button>
        </form>

        <a class="btn" href="{base}/transport/notify?dt={_h(dt_q)}">{_t("Notify drivers")}</a>
        <a class="btn" href="{base}/transport/manifest?dt={_h(dt_q)}">{_t("Full manifest")}</a>
    </div>

    {f'<div class="card" style="border-left:4px solid #f59e0b;"><div class="muted"><b>{_t("Attention")}</b>: {_t("A driver declined or a change occurred. Re-run Auto-Assign and re-notify drivers.")}</div></div>' if replan_needed else ''}

    <h2 onclick="toggleSection('transport-allocate')" style="cursor:pointer;">{_t("Allocate passengers")}</h2>
    <div id="transport-allocate">
        <form class="form-card" method="post" action="{base}/transport/allocate?dt={_h(service_dt_iso)}">
            <div class="form-row">
                <label>{_t("Vehicle")}</label>
                <select name="vehicle_id" required>
                    {''.join(veh_opts) if veh_opts else f'<option value="" disabled>{_t("No active vehicles")}</option>'}
                </select>
            </div>

            <div class="form-row">
                <label>{_t("Ride request")}</label>
                <select name="request_id" required>
                    {''.join(req_opts) if req_opts else f'<option value="" disabled>{_t("No requests")}</option>'}
                </select>
            </div>

            <div class="form-row">
                <label>{_t("Seats")}</label>
                <input type="number" name="seats" min="1" max="20" value="1" required>
            </div>

            <div class="form-actions">
                <button type="submit" class="btn btn-primary">{_t("Allocate")}</button>
            </div>
        </form>
    </div>

    <h2 onclick="toggleSection('transport-requests')" style="cursor:pointer;">{_t("Ride Requests")}</h2>
    <div id="transport-requests">
        <div class="entries-table-wrapper">
            <table class="entries-table">
                <thead>
                    <tr>
                        <th>{_t("Requester")}</th>
                        <th class="numeric">{_t("Party")}</th>
                        <th class="numeric">{_t("Allocated")}</th>
                        <th class="numeric">{_t("Remaining")}</th>
                        <th>{_t("Pickup")}</th>
                        <th>{_t("Status")}</th>
                    </tr>
                </thead>
                <tbody>
                    {''.join(req_rows)}
                </tbody>
            </table>
        </div>
    </div>

    <h2 onclick="toggleSection('transport-allocations')" style="cursor:pointer;">{_t("Allocations")}</h2>
    <div id="transport-allocations">
        <div class="entries-table-wrapper">
            <table class="entries-table">
                <thead>
                    <tr>
                        <th>{_t("Vehicle")}</th>
                        <th>{_t("Driver")}</th>
                        <th>{_t("Requester")}</th>
                        <th class="numeric">{_t("Seats")}</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {''.join(alloc_rows)}
                </tbody>
            </table>
        </div>
    </div>
</div>
"""
    return wrap_page(f"{_t('Transport')} – ChurchOps", "transport", body_html)


@transport_bp.route("/t/<tenant_slug>/transport/allocate", methods=["POST"])
@transport_bp.route("/transport/allocate", methods=["POST"])
@login_required
@permission_required("transport", "edit")
def transport_allocate_post(tenant_slug: str | None = None):
    service_dt_iso = (request.args.get("dt") or "").strip()
    if not service_dt_iso:
        return redirect(f"{_tp(tenant_slug)}/transport/summary")

    try:
        vehicle_id = int(str(request.form.get("vehicle_id", "0")).strip())
        request_id = int(str(request.form.get("request_id", "0")).strip())
        seats = int(str(request.form.get("seats", "1")).strip())
    except Exception:
        return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")

    if vehicle_id <= 0 or request_id <= 0 or seats <= 0:
        return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")

    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)

    v = next(
        (x for x in vehicles if int(x.get("id") or 0) == vehicle_id and bool(x.get("active", True))),
        None,
    )
    r = next(
        (x for x in reqs if int(x.get("id") or 0) == request_id and str(x.get("service_datetime") or "") == service_dt_iso),
        None,
    )

    if not v or not r:
        return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")

    try:
        cap = int(v.get("seat_capacity", 0) or 0)
    except Exception:
        cap = 0

    used = _sum_allocated_for_vehicle(service_dt_iso, vehicle_id)
    remaining_vehicle = max(cap - used, 0)

    try:
        party = int(r.get("party_size", 0) or 0)
    except Exception:
        party = 0

    allocated_req = _sum_allocated_for_request(service_dt_iso, request_id)
    remaining_req = max(party - allocated_req, 0)

    if seats > remaining_vehicle or seats > remaining_req:
        return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")

    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)
    aid = _next_id(allocs)
    allocs.append(
        {
            "id": aid,
            "service_datetime": service_dt_iso,
            "vehicle_id": vehicle_id,
            "request_id": request_id,
            "seats": seats,
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        }
    )
    _save_list(TENANT_KEY_TRANSPORT_ALLOCATIONS, allocs)
    _recompute_request_status(service_dt_iso, request_id)

    return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")


@transport_bp.route("/t/<tenant_slug>/transport/allocations/<int:allocation_id>/delete", methods=["POST"])
@transport_bp.route("/transport/allocations/<int:allocation_id>/delete", methods=["POST"])
@login_required
@permission_required("transport", "edit")
def transport_allocation_delete(allocation_id: int, tenant_slug: str | None = None):
    service_dt_iso = (request.args.get("dt") or "").strip()

    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)
    req_id: Optional[int] = None
    new_allocs: List[Dict[str, Any]] = []
    for a in allocs:
        if int(a.get("id") or 0) == int(allocation_id):
            try:
                req_id = int(a.get("request_id") or 0)
            except Exception:
                req_id = None
            continue
        new_allocs.append(a)

    _save_list(TENANT_KEY_TRANSPORT_ALLOCATIONS, new_allocs)
    if service_dt_iso and req_id:
        _recompute_request_status(service_dt_iso, req_id)

    if service_dt_iso:
        return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")
    return redirect(f"{_tp(tenant_slug)}/transport/summary")


# -------------------------------------------------------------------
# AI helpers: auto-assign, approve, notify, manifests, driver acks
# -------------------------------------------------------------------

def _digits(v: str) -> str:
    return "".join([c for c in (v or "") if c.isdigit()])


@transport_bp.route("/t/<tenant_slug>/transport/plan/auto_assign", methods=["POST"])
@transport_bp.route("/transport/plan/auto_assign", methods=["POST"])
@login_required
@permission_required("transport", "edit")
def transport_plan_auto_assign_post(tenant_slug: str | None = None):
    service_dt_iso = (request.args.get("dt") or "").strip()
    if not service_dt_iso:
        return redirect(f"{_tp(tenant_slug)}/transport/summary")

    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)

    service_reqs = [r for r in reqs if str(r.get("service_datetime") or "") == service_dt_iso]
    active_vehicles = [v for v in vehicles if bool(v.get("active", True))]

    # Remove existing allocations for this service
    kept_allocs = [a for a in allocs if str(a.get("service_datetime") or "") != service_dt_iso]

    # Sort requests largest-first to reduce fragmentation
    def _req_sort_key(r: Dict[str, Any]) -> tuple:
        try:
            party = int(r.get("party_size", 0) or 0)
        except Exception:
            party = 0
        return (-party, str(r.get("created_at") or ""))

    service_reqs_sorted = sorted(service_reqs, key=_req_sort_key)

    # Sort vehicles largest-first
    def _veh_sort_key(v: Dict[str, Any]) -> int:
        try:
            return -int(v.get("seat_capacity", 0) or 0)
        except Exception:
            return 0

    active_vehicles_sorted = sorted(active_vehicles, key=_veh_sort_key)

    remaining_req: Dict[int, int] = {}
    for r in service_reqs_sorted:
        try:
            remaining_req[int(r.get("id") or 0)] = int(r.get("party_size", 0) or 0)
        except Exception:
            remaining_req[int(r.get("id") or 0)] = 0

    # Greedy fill: iterate vehicles, fill from largest remaining requests
    new_allocs: List[Dict[str, Any]] = []
    next_id = _next_id(kept_allocs)

    for v in active_vehicles_sorted:
        vid = int(v.get("id") or 0)
        try:
            cap_left = int(v.get("seat_capacity", 0) or 0)
        except Exception:
            cap_left = 0

        if cap_left <= 0:
            continue

        for r in service_reqs_sorted:
            rid = int(r.get("id") or 0)
            need = max(int(remaining_req.get(rid, 0) or 0), 0)
            if need <= 0:
                continue
            if cap_left <= 0:
                break

            seats = min(cap_left, need)
            if seats <= 0:
                continue

            new_allocs.append(
                {
                    "id": next_id,
                    "service_datetime": service_dt_iso,
                    "vehicle_id": vid,
                    "request_id": rid,
                    "seats": seats,
                    "created_at": _now_iso(),
                    "updated_at": _now_iso(),
                }
            )
            next_id += 1
            cap_left -= seats
            remaining_req[rid] = need - seats

    _save_list(TENANT_KEY_TRANSPORT_ALLOCATIONS, kept_allocs + new_allocs)

    # Update request statuses
    for r in service_reqs_sorted:
        _recompute_request_status(service_dt_iso, int(r.get("id") or 0))

    # Reset plan state (draft) after auto-assign
    plan = _ensure_plan(service_dt_iso)
    plan["status"] = "draft"
    plan["replan_needed"] = False
    plan["updated_at"] = _now_iso()
    _upsert_plan(plan)

    return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")


@transport_bp.route("/t/<tenant_slug>/transport/plan/approve", methods=["POST"])
@transport_bp.route("/transport/plan/approve", methods=["POST"])
@login_required
@permission_required("transport", "edit")
def transport_plan_approve_post(tenant_slug: str | None = None):
    service_dt_iso = (request.args.get("dt") or "").strip()
    if not service_dt_iso:
        return redirect(f"{_tp(tenant_slug)}/transport/summary")

    plan = _ensure_plan(service_dt_iso)
    plan["status"] = "approved"
    plan["approved_at"] = _now_iso()
    plan["approved_by"] = getattr(current_user, "username", "") or str(getattr(current_user, "id", ""))
    plan["updated_at"] = _now_iso()
    _upsert_plan(plan)
    return redirect(f"{_tp(tenant_slug)}/transport/plan?dt={service_dt_iso}")


@transport_bp.route("/t/<tenant_slug>/transport/notify", methods=["GET"])
@transport_bp.route("/transport/notify", methods=["GET"])
@login_required
@permission_required("transport", "edit")
def transport_notify_page(tenant_slug: str | None = None):
    base = _tp(tenant_slug)
    service_dt_iso = (request.args.get("dt") or "").strip()
    if not service_dt_iso:
        return redirect(f"{_tp(tenant_slug)}/transport/summary")

    dt_q = quote_plus(service_dt_iso)
    plan = _ensure_plan(service_dt_iso)

    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)

    v_by_id = {int(v.get("id") or 0): v for v in vehicles}
    r_by_id = {int(r.get("id") or 0): r for r in reqs}

    service_allocs = [a for a in allocs if str(a.get("service_datetime") or "") == service_dt_iso]
    by_vehicle: Dict[int, List[Dict[str, Any]]] = {}
    for a in service_allocs:
        try:
            vid = int(a.get("vehicle_id") or 0)
        except Exception:
            continue
        by_vehicle.setdefault(vid, []).append(a)

    cards_html = ""
    for vid, alloc_list in sorted(by_vehicle.items(), key=lambda kv: kv[0]):
        v = v_by_id.get(vid, {})
        if not v:
            continue

        token = _ensure_driver_token(plan, vid)

        confirm_url = f"{base}/transport/driver/respond/{token}?dt={dt_q}&v={vid}&a=confirm"
        decline_url = f"{base}/transport/driver/respond/{token}?dt={dt_q}&v={vid}&a=decline"
        portal_rel = f"{base}/transport/p/{token}"
        manifest_url = _abs_url(portal_rel)

        driver = v.get("driver_name") or v.get("driver_user_id") or ""
        vehicle_label = v.get("label") or f"#{vid}"
        phone = str(v.get("driver_phone") or "").strip()
        email = str(v.get("driver_email") or "").strip()

        # Build pickup list
        lines: List[str] = []
        n = 1
        for a in alloc_list:
            rid = int(a.get("request_id") or 0)
            seats = int(a.get("seats") or 0)
            r = r_by_id.get(rid, {})
            name = str(r.get("requester_name") or "").strip()
            r_phone = str(r.get("phone") or "").strip()
            addr = str(r.get("pickup_address") or "").strip()
            notes = str(r.get("pickup_notes") or "").strip()
            party = str(r.get("party_size") or "")
            lines.append(f"{n}) {name} ({seats}/{party}) • {r_phone}")
            if addr:
                lines.append(f"    {addr}")
            if notes:
                lines.append(f"    NOTE: {notes}")
            n += 1

        msg_parts = [
            f"ChurchOps Transport — {service_dt_iso}",
            f"Vehicle: {vehicle_label} ({driver})",
            "",
            "Pickups:",
        ]
        if lines:
            msg_parts.extend(lines)
        else:
            msg_parts.append("(No pickups assigned)")
        msg_parts.extend(
            [
                "",
                f"📄 {_t('Driver portal')}: {manifest_url}",
                _t("Open the portal link above to confirm or decline."),
            ]
        )
        msg = "\n".join(msg_parts)

        wa_text = quote_plus(msg)
        wa_link = f"https://wa.me/?text={wa_text}"
        if phone:
            digits = _digits(phone)
            if digits:
                wa_link = f"https://wa.me/{digits}?text={wa_text}"

        sent_at = ""
        notify_map = plan.get("notify") or {}
        if isinstance(notify_map, dict):
            sent_at = str((notify_map.get(str(vid)) or {}).get("sent_at") or "").strip()

        # Defensive: older versions stored HTML tags inside sent_at
        if sent_at:
            cleaned = _strip_tags(sent_at)
            if cleaned != sent_at:
                sent_at = cleaned
                try:
                    node = notify_map.get(str(vid)) if isinstance(notify_map, dict) else None
                    if isinstance(node, dict):
                        node["sent_at"] = cleaned
                        plan["notify"] = notify_map
                        plan["updated_at"] = _now_iso()
                        _upsert_plan(plan)
                except Exception:
                    pass

        cards_html += f"""
        <div class="card">
            <h3>{_h(vehicle_label)} <span class="pill" style="margin-left:8px;">{_h(driver)}</span></h3>
            <p class="muted" style="margin-top:6px;">
                {_t("Driver phone")}: <b>{_h(phone or '-')}</b> · {_t("Email")}: <b>{_h(email or '-')}</b>
                {'· ' + _t('Sent') + ': <b>' + _h(sent_at) + '</b>' if sent_at else ''}
            </p>

            <div class="toolbar" style="margin-top:10px;">
                <a class="btn" href="{wa_link}" target="_blank">{_t("Open WhatsApp")}</a>
                <button class="btn" type="button" onclick="copyText('msg-{vid}')">{_t("Copy message")}</button>
                <a class="btn" href="{manifest_url}" target="_blank">{_t("Driver manifest")}</a>

                <form method="post" action="{base}/transport/notify/mark_sent?dt={dt_q}&v={vid}" style="display:inline;">
                    <button type="submit" class="btn btn-primary">{_t("Mark as sent")}</button>
                </form>
            </div>

            <textarea id="msg-{vid}" rows="12" style="width:100%;margin-top:10px;" spellcheck="false">{_h(msg)}</textarea>

            <p class="muted" style="margin-top:8px;">
                {_t("Confirm / Decline links are included in the message for the driver.")}
            </p>
        </div>
        """

    plan["updated_at"] = _now_iso()
    _upsert_plan(plan)

    body_html = f"""
<div class="page-container">
    <script>
    function copyText(id) {{
        var el = document.getElementById(id);
        if (!el) return;
        el.select();
        el.setSelectionRange(0, 999999);
        try {{ document.execCommand('copy'); }} catch (e) {{}}
    }}
    </script>

    <h1>{_t("Notify drivers")}</h1>
    <p class="subtitle">
        {_t("Service date/time")}: <b>{_h(service_dt_iso)}</b>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Plan")}: {_plan_pill(str(plan.get('status') or 'draft'))}</span>
    </p>

    <div class="toolbar">
        <a class="btn" href="{base}/transport/plan?dt={_h(dt_q)}">{_t("Back to planner")}</a>
        <a class="btn" href="{base}/transport/manifest?dt={_h(dt_q)}">{_t("Full manifest")}</a>
    </div>

    {cards_html if cards_html else f'<div class="card muted">{_t("No allocations for this service yet.")}</div>'}
</div>
"""
    return wrap_page(f"{_t('Notify drivers')} – ChurchOps", "transport", body_html)


@transport_bp.route('/t/<tenant_slug>/transport/p/<token>', methods=['GET'])
@transport_bp.route('/transport/p/<token>', methods=['GET'])
def transport_driver_portal_short(token: str, tenant_slug: str | None = None):
    tok = (token or '').strip()
    res = _resolve_driver_token(tok)
    if not res:
        body_html = f"<div class='page-container'><div class='card'><p class='error'>{_t('Invalid link.')}</p></div></div>"
        return wrap_page(f"{_t('Driver portal')} – ChurchOps", 'transport', body_html)

    service_dt_iso, vid = res
    dt_q = quote_plus(service_dt_iso)
    base = _tp(tenant_slug)
    return redirect(f"{base}/transport/driver/manifest/{tok}?dt={dt_q}&v={vid}")




@transport_bp.route("/t/<tenant_slug>/transport/notify/mark_sent", methods=["POST"])
@transport_bp.route("/transport/notify/mark_sent", methods=["POST"])
@login_required
@permission_required("transport", "edit")
def transport_notify_mark_sent(tenant_slug: str | None = None):
    service_dt_iso = (request.args.get("dt") or "").strip()
    try:
        vid = int(str(request.args.get("v") or "0").strip())
    except Exception:
        vid = 0

    if not service_dt_iso or vid <= 0:
        return redirect(f"{_tp(tenant_slug)}/transport/summary")

    plan = _ensure_plan(service_dt_iso)
    notify = plan.get("notify") or {}
    if not isinstance(notify, dict):
        notify = {}
    notify[str(vid)] = {
        "sent_at": _now_iso(),
        "sent_by": getattr(current_user, "username", "") or str(getattr(current_user, "id", "")),
    }
    plan["notify"] = notify
    plan["updated_at"] = _now_iso()
    _upsert_plan(plan)

    return redirect(f"{_tp(tenant_slug)}/transport/notify?dt={service_dt_iso}")


@transport_bp.route("/t/<tenant_slug>/transport/driver/respond/<token>", methods=["GET"])
def transport_driver_respond(tenant_slug: str, token: str):
    token = (token or "").strip()
    service_dt_iso = (request.args.get("dt") or "").strip()
    action = (request.args.get("a") or "").strip().lower()
    try:
        vid = int(str(request.args.get("v") or "0").strip())
    except Exception:
        vid = 0

    if not token or not service_dt_iso or vid <= 0 or action not in ("confirm", "decline"):
        body_html = f"<div class='page-container'><div class='card'><p class='error'>{_t('Invalid link.')}</p></div></div>"
        return wrap_page(f"{_t('Transport')} – ChurchOps", "transport", body_html)

    plan = _ensure_plan(service_dt_iso)
    toks = plan.get("driver_tokens") or {}
    expected = str(toks.get(str(vid)) or "").strip() if isinstance(toks, dict) else ""
    if expected != token:
        body_html = f"<div class='page-container'><div class='card'><p class='error'>{_t('Invalid token.')}</p></div></div>"
        return wrap_page(f"{_t('Transport')} – ChurchOps", "transport", body_html)

    status = "confirmed" if action == "confirm" else "declined"
    _set_driver_ack(plan, vid, status)

    body_html = f"""
<div class="page-container">
    <div class="card">
        <h1>{_t("Thanks!")}</h1>
        <p class="muted">{_t("Your response has been recorded.")}</p>
        <p style="margin-top:10px;">
            <b>{_t("Status")}:</b> <span class="pill">{_h(status)}</span>
        </p>
    </div>
</div>
"""
    return wrap_page(f"{_t('Driver response')} – ChurchOps", "transport", body_html)


@transport_bp.route("/t/<tenant_slug>/transport/driver/manifest/<token>", methods=["GET"])
def transport_driver_manifest_token(tenant_slug: str, token: str):
    token = (token or "").strip()
    service_dt_iso = (request.args.get("dt") or "").strip()
    try:
        vid = int(str(request.args.get("v") or "0").strip())
    except Exception:
        vid = 0

    if not token or not service_dt_iso or vid <= 0:
        body_html = f"<div class='page-container'><div class='card'><p class='error'>{_t('Invalid link.')}</p></div></div>"
        return wrap_page(f"{_t('Transport')} – ChurchOps", "transport", body_html)

    plan = _ensure_plan(service_dt_iso)
    toks = plan.get("driver_tokens") or {}
    expected = str(toks.get(str(vid)) or "").strip() if isinstance(toks, dict) else ""
    if expected != token:
        body_html = f"<div class='page-container'><div class='card'><p class='error'>{_t('Invalid token.')}</p></div></div>"
        return wrap_page(f"{_t('Transport')} – ChurchOps", "transport", body_html)

    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)

    v = next((x for x in vehicles if int(x.get("id") or 0) == vid), {})
    driver = v.get("driver_name") or v.get("driver_user_id") or ""
    vehicle_label = v.get("label") or f"#{vid}"

    r_by_id = {int(r.get("id") or 0): r for r in reqs}
    service_allocs = [a for a in allocs if str(a.get("service_datetime") or "") == service_dt_iso and int(a.get("vehicle_id") or 0) == vid]

    rows = ""
    n = 1
    for a in service_allocs:
        rid = int(a.get("request_id") or 0)
        seats = int(a.get("seats") or 0)
        r = r_by_id.get(rid, {})
        rows += f"""
        <tr>
            <td>{n}</td>
            <td><b>{_h(r.get('requester_name',''))}</b><div class="muted">{_h(r.get('phone',''))}</div></td>
            <td>{_h(r.get('party_size',''))}</td>
            <td>{seats}</td>
            <td class="muted">{_h(r.get('pickup_address',''))}<div class="muted">{_h(r.get('pickup_notes',''))}</div></td>
        </tr>
        """
        n += 1


    dt_q = quote_plus(service_dt_iso)
    confirm_url = f"/t/{tenant_slug}/transport/driver/respond/{token}?dt={dt_q}&v={vid}&a=confirm"
    decline_url = f"/t/{tenant_slug}/transport/driver/respond/{token}?dt={dt_q}&v={vid}&a=decline"

    ack_status = ""
    ack_at = ""
    ack_map = plan.get("driver_ack") or {}
    if isinstance(ack_map, dict):
        info = ack_map.get(str(vid)) or {}
        if isinstance(info, dict):
            ack_status = str(info.get("status") or "").strip()
            ack_at = str(info.get("at") or "").strip()

    body_html = f"""
<div class="page-container">
    <h1>{_t("Driver Manifest")}</h1>
    <p class="subtitle">
        {_t("Service date/time")}: <b>{_h(service_dt_iso)}</b>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Vehicle")}: <b>{_h(vehicle_label)}</b></span>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Driver")}: <b>{_h(driver)}</b></span>
    </p>


    <div class="toolbar" style="margin-top:10px;">
        <a class="btn btn-primary" href="{confirm_url}">✅ {_t("Confirm")}</a>
        <a class="btn" href="{decline_url}">❌ {_t("Decline")}</a>
        {f'<span class="pill" style="margin-left:8px;">{_h(ack_status)}</span>' if ack_status else ''}
        {f'<span class="muted" style="margin-left:8px;font-size:12px;">{_h(ack_at)}</span>' if ack_at else ''}
    </div>
    <p class="muted" style="margin-top:8px;">{_t("Please confirm or decline so the transport team can finalize the plan.")}</p>

    <div class="card">
        <table class="entries-table">
            <thead>
                <tr>
                    <th>#</th>
                    <th>{_t("Requester")}</th>
                    <th>{_t("Party")}</th>
                    <th>{_t("Seats")}</th>
                    <th>{_t("Pickup")}</th>
                </tr>
            </thead>
            <tbody>
                {rows if rows else f'<tr><td colspan="5" class="muted">{_t("No pickups assigned.")}</td></tr>'}
            </tbody>
        </table>
    </div>
</div>
"""
    return wrap_page(f"{_t('Driver Manifest')} – ChurchOps", "transport", body_html)


@transport_bp.route("/t/<tenant_slug>/transport/manifest", methods=["GET"])
@transport_bp.route("/transport/manifest", methods=["GET"])
@login_required
@permission_required("transport", "view")
def transport_manifest_page(tenant_slug: str | None = None):
    base = _tp(tenant_slug)
    service_dt_iso = (request.args.get("dt") or "").strip()
    if not service_dt_iso:
        return redirect(f"{_tp(tenant_slug)}/transport/summary")

    dt_q = quote_plus(service_dt_iso)
    vehicles = _load_list(TENANT_KEY_TRANSPORT_VEHICLES)
    reqs = _load_list(TENANT_KEY_TRANSPORT_REQUESTS)
    allocs = _load_list(TENANT_KEY_TRANSPORT_ALLOCATIONS)

    v_by_id = {int(v.get("id") or 0): v for v in vehicles}
    r_by_id = {int(r.get("id") or 0): r for r in reqs}

    service_allocs = [a for a in allocs if str(a.get("service_datetime") or "") == service_dt_iso]
    by_vehicle: Dict[int, List[Dict[str, Any]]] = {}
    for a in service_allocs:
        try:
            by_vehicle.setdefault(int(a.get("vehicle_id") or 0), []).append(a)
        except Exception:
            continue

    blocks = ""
    for vid, alloc_list in sorted(by_vehicle.items(), key=lambda kv: kv[0]):
        v = v_by_id.get(vid, {})
        if not v:
            continue
        driver = v.get("driver_name") or v.get("driver_user_id") or ""
        vehicle_label = v.get("label") or f"#{vid}"

        rows = ""
        n = 1
        for a in alloc_list:
            rid = int(a.get("request_id") or 0)
            seats = int(a.get("seats") or 0)
            r = r_by_id.get(rid, {})
            rows += f"""
            <tr>
                <td>{n}</td>
                <td><b>{_h(r.get('requester_name',''))}</b><div class="muted">{_h(r.get('phone',''))}</div></td>
                <td>{_h(r.get('party_size',''))}</td>
                <td>{seats}</td>
                <td class="muted">{_h(r.get('pickup_address',''))}<div class="muted">{_h(r.get('pickup_notes',''))}</div></td>
            </tr>
            """
            n += 1

        blocks += f"""
        <div class="card">
            <h3>{_h(vehicle_label)} <span class="pill" style="margin-left:8px;">{_h(driver)}</span></h3>
            <table class="entries-table" style="margin-top:10px;">
                <thead>
                    <tr>
                        <th>#</th>
                        <th>{_t("Requester")}</th>
                        <th>{_t("Party")}</th>
                        <th>{_t("Seats")}</th>
                        <th>{_t("Pickup")}</th>
                    </tr>
                </thead>
                <tbody>
                    {rows if rows else f'<tr><td colspan="5" class="muted">{_t("No pickups assigned.")}</td></tr>'}
                </tbody>
            </table>
        </div>
        """

    body_html = f"""
<div class="page-container">
    <h1>{_t("Transport Manifest")}</h1>
    <p class="subtitle">
        {_t("Service date/time")}: <b>{_h(service_dt_iso)}</b>
        <span style="margin-left:10px;font-size:12px;opacity:.7;">{_t("Tenant")}: <b>{_tenant_badge()}</b></span>
    </p>

    <div class="toolbar">
        <a class="btn" href="{base}/transport/summary">{_t("Back to summary")}</a>
        <a class="btn" href="{base}/transport/plan?dt={_h(dt_q)}">{_t("Open planner")}</a>
    </div>

    {blocks if blocks else f'<div class="card muted">{_t("No allocations yet.")}</div>'}
</div>
"""
    return wrap_page(f"{_t('Transport Manifest')} – ChurchOps", "transport", body_html)


# -------------------------------------------------------------------
# QR helper for public request link (no python qrcode dependency)
# -------------------------------------------------------------------

@transport_bp.route("/t/<tenant_slug>/transport/request/qr.png", methods=["GET"])
def transport_request_qr_png(tenant_slug: str):
    url = f"/t/{tenant_slug}/transport/request"
    data = quote_plus(url)
    return redirect(f"https://api.qrserver.com/v1/create-qr-code/?size=260x260&data={data}")


@transport_bp.route("/t/<tenant_slug>/transport/request/qr", methods=["GET"])
def transport_request_qr_page(tenant_slug: str):
    url = f"/t/{tenant_slug}/transport/request"
    body_html = f"""
<div class="page-container">
    <div class="card">
        <h1>{_t("Scan to request a ride")}</h1>
        <p class="muted">{_t("Scan this QR code to open the ride request form.")}</p>
        <div style="margin-top:14px;">
            <img src="/t/{tenant_slug}/transport/request/qr.png" alt="QR" style="width:260px;height:260px;border-radius:12px;">
        </div>
        <div class="toolbar" style="margin-top:14px;">
            <a class="btn btn-primary" href="{url}">{_t("Open request form")}</a>
        </div>
        <p class="muted" style="margin-top:10px;">{_h(url)}</p>
    </div>
</div>
"""
    return wrap_page(f"{_t('Transport QR')} – ChurchOps", "transport", body_html)
