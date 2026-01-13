# backend/churchops/routes/resources.py

from __future__ import annotations

from datetime import datetime
from typing import Optional

from flask import Blueprint, g, redirect, request, session, url_for
from flask_login import login_required, current_user
from markupsafe import escape

from churchops.access_control import permission_required
from churchops.i18n import t as _t_core
from churchops.layout import wrap_page
from churchops.models import db

from churchops.models_resources import (
    Asset,
    AssetCheckout,
    AssetMaintenance,
    SupplyItem,
    SupplyMovement,
    ResourceRequest,
    ResourceRequestLine,
    ResourceRequestLog,
)

resources_bp = Blueprint("resources", __name__)


def _tenant_slug() -> str:
    slug = (getattr(g, "tenant_slug", None) or "").strip().lower()
    return slug or "demo"


def _h(v: object) -> str:
    return escape("" if v is None else str(v))


def _now() -> datetime:
    return datetime.utcnow()



def _lang() -> str:
    """Resolve active language for i18n."""
    try:
        v = getattr(g, "lang", None)
        if v:
            return str(v)
    except Exception:
        pass
    return "en"


def _t(key: str, default: str | None = None) -> str:
    """Translate helper that binds the current language."""
    try:
        if default is None:
            return _t_core(key, _lang())
        return _t_core(key, _lang(), default)
    except TypeError:
        # Defensive fallback if signature differs
        try:
            return _t_core(key, _lang())  # type: ignore[misc]
        except Exception:
            return default if default is not None else key
    except Exception:
        return default if default is not None else key

def _flash_banner(msg: str, kind: str = "info") -> str:
    # This app uses inline HTML pages; keep a small banner helper for success/error.
    klass = "banner"
    if kind == "ok":
        klass += " banner-ok"
    elif kind == "err":
        klass += " banner-err"
    return f'<div class="{klass}">{_h(msg)}</div>'


@resources_bp.route("/resources/summary", methods=["GET"])
@login_required
def resources_summary() -> str:
    tslug = _tenant_slug()

    assets_count = Asset.query.filter_by(tenant_slug=tslug).count()
    supplies_count = SupplyItem.query.filter_by(tenant_slug=tslug).count()
    open_requests = ResourceRequest.query.filter_by(tenant_slug=tslug).filter(ResourceRequest.status != "CLOSED").count()

    low_stock = SupplyItem.query.filter_by(tenant_slug=tslug).filter(SupplyItem.current_stock <= SupplyItem.min_stock).count()

    total_assets = assets_count
    total_supplies = supplies_count

    body = f"""
<div class="page-container">
<div class="page-header">
  <div>
    <h2>{_t("Resources")}</h2>
    <div class="muted">{_t("Assets + Supplies + Requests")}</div>
  </div>
  <div class="btn-row">
    <a class="btn" href="/resources/assets">{_t("Assets")}</a>
    <a class="btn" href="/resources/supplies">{_t("Supplies")}</a>
    <a class="btn" href="/resources/requests">{_t("Requests")}</a>
  </div>
</div>

<div class="cards">
  <div class="card">
    <div class="card-k">{_t("Assets")}</div>
    <div class="card-v">{assets_count}</div>
    <div class="card-a"><a href="/resources/assets">{_t("Manage assets")}</a></div>
  </div>

  <div class="card">
    <div class="card-k">{_t("Supplies")}</div>
    <div class="card-v">{supplies_count}</div>
    <div class="card-a"><a href="/resources/supplies">{_t("Manage supplies")}</a></div>
  </div>

  <div class="card">
    <div class="card-k">{_t("Open requests")}</div>
    <div class="card-v">{open_requests}</div>
    <div class="card-a"><a href="/resources/requests">{_t("View requests")}</a></div>
  </div>

  <div class="card">
    <div class="card-k">{_t("Low stock")}</div>
    <div class="card-v">{low_stock}</div>
    <div class="card-a"><a href="/resources/supplies?low=1">{_t("View low stock")}</a></div>
  </div>
</div>

</div>

<style>
..page-container{{max-width:1100px;margin:0 auto;padding:0 12px;}}
  .page-header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px; }}
  .btn-row {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .cards {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:12px; }}
  .card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; background: rgba(255,255,255,.92); }}
  body.dark-mode .card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  .card-k {{ font-size:12px; opacity:.75; }}
  .card-v {{ font-size:28px; font-weight:800; margin-top:6px; }}
  .card-a a {{ font-size:13px; opacity:.85; text-decoration:none; }}
  .card-a a:hover {{ text-decoration:underline; opacity:1; }}
  .muted {{ opacity:.75; font-size:13px; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.45); text-decoration:none; font-size:13px; }}
  .btn:hover {{ box-shadow: 0 6px 16px rgba(15,23,42,.12); }}
  body.dark-mode .btn {{ border-color: rgba(51,65,85,.9); }}
</style>
"""

    return wrap_page(_t("Resources"), "resources", body)


@resources_bp.route("/resources/assets", methods=["GET", "POST"])
@login_required
def resources_assets() -> str:
    tslug = _tenant_slug()
    banner = ""

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            banner = _flash_banner(_t("Asset name is required."), "err")
        else:
            a = Asset(
                tenant_slug=tslug,
                name=name,
                category=(request.form.get("category") or "General").strip() or "General",
                asset_tag=(request.form.get("asset_tag") or "").strip() or None,
                serial_number=(request.form.get("serial_number") or "").strip() or None,
                location=(request.form.get("location") or "").strip() or None,
                custodian=(request.form.get("custodian") or "").strip() or None,
                purchase_date=(request.form.get("purchase_date") or "").strip() or None,
                purchase_cost=float(request.form.get("purchase_cost") or 0) if (request.form.get("purchase_cost") or "").strip() else None,
                condition=(request.form.get("condition") or "Good").strip() or "Good",
                status=(request.form.get("status") or "AVAILABLE").strip() or "AVAILABLE",
                notes=(request.form.get("notes") or "").strip() or None,
            )
            db.session.add(a)
            db.session.commit()
            return redirect("/resources/assets")

    assets = Asset.query.filter_by(tenant_slug=tslug).order_by(Asset.category.asc(), Asset.name.asc()).all()

    rows = []
    for a in assets:
        rows.append(
            f"""
<tr>
  <td><a href="/resources/assets/{a.id}">{_h(a.name)}</a></td>
  <td>{_h(a.category)}</td>
  <td>{_h(a.asset_tag or "")}</td>
  <td>{_h(a.location or "")}</td>
  <td><span class="pill">{_h(a.status)}</span></td>
</tr>
"""
        )

    body = f"""
<div class="page-container">
<div class="page-header">
  <div>
    <h2>{_t("Assets")}</h2>
    <div class="muted">{_t("Register, checkout, return, and track maintenance.")}</div>
  </div>
  <div class="btn-row">
    <a class="btn" href="/resources/summary">← {_t("Back")}</a>
  </div>
</div>

{banner}

<div class="form-card">
  <h3 style="margin:0 0 10px;">{_t("Add asset")}</h3>
  <form method="post">
    <div class="grid">
      <label>{_t("Name")}<input name="name" required></label>
      <label>{_t("Category")}<input name="category" placeholder="Media, Hospitality, etc"></label>
      <label>{_t("Asset tag")}<input name="asset_tag" placeholder="CH-AV-001"></label>
      <label>{_t("Serial #")}<input name="serial_number"></label>
      <label>{_t("Location")}<input name="location"></label>
      <label>{_t("Custodian")}<input name="custodian"></label>
      <label>{_t("Purchase date")}<input name="purchase_date" placeholder="YYYY-MM-DD"></label>
      <label>{_t("Purchase cost")}<input name="purchase_cost" type="number" step="0.01"></label>
      <label>{_t("Condition")}
        <select name="condition">
          <option>Good</option><option>Fair</option><option>Poor</option>
        </select>
      </label>
      <label>{_t("Status")}
        <select name="status">
          <option value="AVAILABLE">AVAILABLE</option>
          <option value="IN_USE">IN_USE</option>
          <option value="UNDER_REPAIR">UNDER_REPAIR</option>
          <option value="MISSING">MISSING</option>
          <option value="RETIRED">RETIRED</option>
        </select>
      </label>
    </div>
    <label style="display:block;margin-top:10px;">{_t("Notes")}
      <textarea name="notes" rows="2"></textarea>
    </label>
    <div style="margin-top:10px;">
      <button class="btn btn-primary" type="submit">{_t("Save")}</button>
    </div>
  </form>
</div>

<div class="table-card">
  <table class="tbl">
    <thead>
      <tr>
        <th>{_t("Name")}</th>
        <th>{_t("Category")}</th>
        <th>{_t("Tag")}</th>
        <th>{_t("Location")}</th>
        <th>{_t("Status")}</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows) if rows else f'<tr><td colspan="5" class="muted">{_t("No assets yet.")}</td></tr>'}
    </tbody>
  </table>
</div>

</div>

<style>
.page-container{{max-width:1100px;margin:0 auto;padding:0 12px;}}
  .page-header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px; }}
  .muted {{ opacity:.75; font-size:13px; }}
  .btn-row {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.45); text-decoration:none; font-size:13px; }}
  .btn-primary {{ background: rgba(16,185,129,.12); }}
  .btn:hover {{ box-shadow: 0 6px 16px rgba(15,23,42,.12); }}
  .form-card, .table-card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; margin-bottom:12px; background: rgba(255,255,255,.92); }}
  body.dark-mode .form-card, body.dark-mode .table-card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  .grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:10px; }}
  label input, label select, textarea {{ width:100%; margin-top:4px; padding:8px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.5); background:transparent; color:inherit; }}
  .tbl {{ width:100%; border-collapse: collapse; }}
  .tbl th, .tbl td {{ padding:10px 8px; border-bottom:1px solid rgba(148,163,184,.25); font-size:13px; }}
  .tbl th {{ text-align:left; font-size:12px; opacity:.75; }}
  .pill {{ display:inline-flex; padding:3px 10px; border-radius:999px; border:1px solid rgba(148,163,184,.45); font-size:12px; opacity:.85; }}
  .banner {{ padding:10px 12px; border-radius:12px; border:1px solid rgba(148,163,184,.4); margin-bottom:12px; }}
  .banner-ok {{ border-color: rgba(16,185,129,.6); }}
  .banner-err {{ border-color: rgba(239,68,68,.6); }}
</style>
"""
    return wrap_page(_t("Assets"), "resources", body)


@resources_bp.route("/resources/assets/<int:asset_id>", methods=["GET", "POST"])
@login_required
def resources_asset_detail(asset_id: int) -> str:
    tslug = _tenant_slug()
    banner = ""

    asset = Asset.query.filter_by(tenant_slug=tslug, id=asset_id).first_or_404()

    action = (request.form.get("_action") or "").strip()
    if request.method == "POST" and action:
        if action == "checkout":
            to = (request.form.get("checked_out_to") or "").strip()
            if not to:
                banner = _flash_banner(_t("Checked-out-to is required."), "err")
            else:
                co = AssetCheckout(
                    tenant_slug=tslug,
                    asset_id=asset.id,
                    checked_out_to=to,
                    purpose=(request.form.get("purpose") or "").strip() or None,
                    needed_date=(request.form.get("needed_date") or "").strip() or None,
                    start_time=(request.form.get("start_time") or "").strip() or None,
                    end_time=(request.form.get("end_time") or "").strip() or None,
                    status="OUT",
                )
                db.session.add(co)
                asset.status = "IN_USE"
                db.session.commit()
                return redirect(f"/resources/assets/{asset.id}")
        elif action == "return":
            checkout_id = int(request.form.get("checkout_id") or 0)
            co = AssetCheckout.query.filter_by(tenant_slug=tslug, id=checkout_id, asset_id=asset.id).first()
            if not co or co.status != "OUT":
                banner = _flash_banner(_t("Checkout not found."), "err")
            else:
                co.status = "RETURNED"
                co.checked_in_at = _now()
                asset.status = "AVAILABLE"
                db.session.commit()
                return redirect(f"/resources/assets/{asset.id}")
        elif action == "maintenance_open":
            issue = (request.form.get("issue") or "").strip()
            if not issue:
                banner = _flash_banner(_t("Issue is required."), "err")
            else:
                m = AssetMaintenance(
                    tenant_slug=tslug,
                    asset_id=asset.id,
                    issue=issue,
                    vendor=(request.form.get("vendor") or "").strip() or None,
                    cost=float(request.form.get("cost") or 0) if (request.form.get("cost") or "").strip() else None,
                    status="OPEN",
                )
                db.session.add(m)
                asset.status = "UNDER_REPAIR"
                db.session.commit()
                return redirect(f"/resources/assets/{asset.id}")
        elif action == "maintenance_close":
            mid = int(request.form.get("maintenance_id") or 0)
            m = AssetMaintenance.query.filter_by(tenant_slug=tslug, id=mid, asset_id=asset.id).first()
            if not m or m.status != "OPEN":
                banner = _flash_banner(_t("Maintenance ticket not found."), "err")
            else:
                m.status = "CLOSED"
                m.closed_at = _now()
                m.action_taken = (request.form.get("action_taken") or "").strip() or m.action_taken
                # If there are no other open tickets, bring asset back to AVAILABLE
                open_left = AssetMaintenance.query.filter_by(tenant_slug=tslug, asset_id=asset.id, status="OPEN").count()
                if open_left <= 1:
                    asset.status = "AVAILABLE"
                db.session.commit()
                return redirect(f"/resources/assets/{asset.id}")

    # load history
    checkouts = AssetCheckout.query.filter_by(tenant_slug=tslug, asset_id=asset.id).order_by(AssetCheckout.checked_out_at.desc()).limit(15).all()
    maint = AssetMaintenance.query.filter_by(tenant_slug=tslug, asset_id=asset.id).order_by(AssetMaintenance.opened_at.desc()).limit(15).all()

    checkout_rows = []
    for co in checkouts:
        checkout_rows.append(
            f"""
<tr>
  <td>{_h(co.checked_out_to)}</td>
  <td>{_h(co.needed_date or "")} {_h(co.start_time or "")}-{_h(co.end_time or "")}</td>
  <td>{_h(co.status)}</td>
  <td>{_h(co.checked_out_at.strftime("%Y-%m-%d %H:%M"))}</td>
  <td>{_h(co.checked_in_at.strftime("%Y-%m-%d %H:%M")) if co.checked_in_at else ""}</td>
  <td>
    {'' if co.status != 'OUT' else f'''
    <form method="post" style="margin:0;">
      <input type="hidden" name="_action" value="return">
      <input type="hidden" name="checkout_id" value="{co.id}">
      <button class="btn btn-sm" type="submit">{_t("Return")}</button>
    </form>
    '''}
  </td>
</tr>
"""
        )

    maint_rows = []
    for m in maint:
        maint_rows.append(
            f"""
<tr>
  <td>{_h(m.issue)}</td>
  <td>{_h(m.vendor or "")}</td>
  <td>{_h(m.cost or "")}</td>
  <td>{_h(m.status)}</td>
  <td>{_h(m.opened_at.strftime("%Y-%m-%d %H:%M"))}</td>
  <td>
    {'' if m.status != 'OPEN' else f'''
    <form method="post" style="margin:0;">
      <input type="hidden" name="_action" value="maintenance_close">
      <input type="hidden" name="maintenance_id" value="{m.id}">
      <input name="action_taken" placeholder="{_t("Action taken")}" style="width:220px;padding:6px 8px;border-radius:10px;border:1px solid rgba(148,163,184,.45);margin-right:6px;">
      <button class="btn btn-sm" type="submit">{_t("Close")}</button>
    </form>
    '''}
  </td>
</tr>
"""
        )

    body = f"""
<div class="page-container">
<div class="page-header">
  <div>
    <h2>{_h(asset.name)}</h2>
    <div class="muted">{_t("Status")}: <b>{_h(asset.status)}</b> • {_t("Category")}: {_h(asset.category)}</div>
  </div>
  <div class="btn-row">
    <a class="btn" href="/resources/assets">← {_t("Back")}</a>
  </div>
</div>

{banner}

<div class="cards">
  <div class="card">
    <div class="card-k">{_t("Tag")}</div>
    <div class="card-v">{_h(asset.asset_tag or "—")}</div>
  </div>
  <div class="card">
    <div class="card-k">{_t("Location")}</div>
    <div class="card-v">{_h(asset.location or "—")}</div>
  </div>
  <div class="card">
    <div class="card-k">{_t("Custodian")}</div>
    <div class="card-v">{_h(asset.custodian or "—")}</div>
  </div>
</div>

<div class="split">
  <div class="form-card">
    <h3 style="margin:0 0 10px;">{_t("Checkout")}</h3>
    <form method="post">
      <input type="hidden" name="_action" value="checkout">
      <label>{_t("Checked out to")}<input name="checked_out_to" required></label>
      <label>{_t("Purpose")}<input name="purpose"></label>
      <div class="grid2">
        <label>{_t("Date")}<input name="needed_date" placeholder="YYYY-MM-DD"></label>
        <label>{_t("Start")}<input name="start_time" placeholder="HH:MM"></label>
        <label>{_t("End")}<input name="end_time" placeholder="HH:MM"></label>
      </div>
      <div style="margin-top:10px;">
        <button class="btn btn-primary" type="submit">{_t("Checkout")}</button>
      </div>
    </form>
  </div>

  <div class="form-card">
    <h3 style="margin:0 0 10px;">{_t("Maintenance")}</h3>
    <form method="post">
      <input type="hidden" name="_action" value="maintenance_open">
      <label>{_t("Issue")}<input name="issue" required></label>
      <div class="grid2">
        <label>{_t("Vendor")}<input name="vendor"></label>
        <label>{_t("Cost")}<input name="cost" type="number" step="0.01"></label>
      </div>
      <div style="margin-top:10px;">
        <button class="btn" type="submit">{_t("Open ticket")}</button>
      </div>
    </form>
  </div>
</div>

<div class="table-card">
  <h3 style="margin:0 0 10px;">{_t("Recent checkouts")}</h3>
  <table class="tbl">
    <thead>
      <tr>
        <th>{_t("To")}</th>
        <th>{_t("When")}</th>
        <th>{_t("Status")}</th>
        <th>{_t("Out")}</th>
        <th>{_t("In")}</th>
        <th></th>
      </tr>
    </thead>
    <tbody>
      {''.join(checkout_rows) if checkout_rows else f'<tr><td colspan="6" class="muted">{_t("No checkouts yet.")}</td></tr>'}
    </tbody>
  </table>
</div>

<div class="table-card">
  <h3 style="margin:0 0 10px;">{_t("Maintenance history")}</h3>
  <table class="tbl">
    <thead>
      <tr>
        <th>{_t("Issue")}</th>
        <th>{_t("Vendor")}</th>
        <th>{_t("Cost")}</th>
        <th>{_t("Status")}</th>
        <th>{_t("Opened")}</th>
        <th></th>
      </tr>
    </thead>
    <tbody>
      {''.join(maint_rows) if maint_rows else f'<tr><td colspan="6" class="muted">{_t("No maintenance tickets yet.")}</td></tr>'}
    </tbody>
  </table>
</div>

</div>

<style>
.page-container{{max-width:1100px;margin:0 auto;padding:0 12px;}}
  .page-header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px; }}
  .muted {{ opacity:.75; font-size:13px; }}
  .btn-row {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.45); text-decoration:none; font-size:13px; cursor:pointer; background:transparent; color:inherit; }}
  .btn-sm {{ padding:5px 8px; font-size:12px; }}
  .btn-primary {{ background: rgba(16,185,129,.12); }}
  .btn:hover {{ box-shadow: 0 6px 16px rgba(15,23,42,.12); }}
  .cards {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap:12px; margin-bottom:12px; }}
  .card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; background: rgba(255,255,255,.92); }}
  body.dark-mode .card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  .card-k {{ font-size:12px; opacity:.75; }}
  .card-v {{ font-size:14px; font-weight:700; margin-top:6px; }}
  .form-card, .table-card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; margin-bottom:12px; background: rgba(255,255,255,.92); }}
  body.dark-mode .form-card, body.dark-mode .table-card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  label input, textarea {{ width:100%; margin-top:4px; padding:8px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.5); background:transparent; color:inherit; }}
  .grid2 {{ display:grid; grid-template-columns: 1fr 1fr 1fr; gap:10px; }}
  .split {{ display:grid; grid-template-columns: 1fr 1fr; gap:12px; }}
  @media (max-width: 900px) {{ .split {{ grid-template-columns: 1fr; }} .grid2 {{ grid-template-columns: 1fr; }} }}
  .tbl {{ width:100%; border-collapse: collapse; }}
  .tbl th, .tbl td {{ padding:10px 8px; border-bottom:1px solid rgba(148,163,184,.25); font-size:13px; vertical-align: top; }}
  .tbl th {{ text-align:left; font-size:12px; opacity:.75; }}
  .banner {{ padding:10px 12px; border-radius:12px; border:1px solid rgba(148,163,184,.4); margin-bottom:12px; }}
  .banner-ok {{ border-color: rgba(16,185,129,.6); }}
  .banner-err {{ border-color: rgba(239,68,68,.6); }}
</style>
"""
    return wrap_page(_t("Asset"), "resources", body)


@resources_bp.route("/resources/supplies", methods=["GET", "POST"])
@login_required
def resources_supplies() -> str:
    tslug = _tenant_slug()
    banner = ""

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            banner = _flash_banner(_t("Supply name is required."), "err")
        else:
            si = SupplyItem(
                tenant_slug=tslug,
                name=name,
                category=(request.form.get("category") or "General").strip() or "General",
                unit=(request.form.get("unit") or "pcs").strip() or "pcs",
                min_stock=float(request.form.get("min_stock") or 0) if (request.form.get("min_stock") or "").strip() else 0.0,
                current_stock=float(request.form.get("current_stock") or 0) if (request.form.get("current_stock") or "").strip() else 0.0,
                storage_location=(request.form.get("storage_location") or "").strip() or None,
                notes=(request.form.get("notes") or "").strip() or None,
            )
            db.session.add(si)
            db.session.commit()
            return redirect("/resources/supplies")

    q_low = (request.args.get("low") or "").strip()
    qry = SupplyItem.query.filter_by(tenant_slug=tslug)
    if q_low == "1":
        qry = qry.filter(SupplyItem.current_stock <= SupplyItem.min_stock)

    items = qry.order_by(SupplyItem.category.asc(), SupplyItem.name.asc()).all()

    rows = []
    for it in items:
        low = it.current_stock <= it.min_stock
        low_cls = "row-low" if low else ""
        rows.append(
            f"""
<tr class="{low_cls}">
  <td><a href="/resources/supplies/{it.id}">{_h(it.name)}</a></td>
  <td>{_h(it.category)}</td>
  <td>{_h(it.current_stock)} {_h(it.unit)}</td>
  <td>{_h(it.min_stock)} {_h(it.unit)}</td>
  <td>{_h(it.storage_location or "")}</td>
</tr>
"""
        )

    body = f"""
<div class="page-container">
<div class="page-header">
  <div>
    <h2>{_t("Supplies")}</h2>
    <div class="muted">{_t("Track stock (receive, issue, adjust) and low-stock items.")}</div>
  </div>
  <div class="btn-row">
    <a class="btn" href="/resources/summary">← {_t("Back")}</a>
    <a class="btn" href="/resources/supplies?low=1">{_t("Low stock")}</a>
    <a class="btn" href="/resources/supplies">{_t("All")}</a>
  </div>
</div>

{banner}

<div class="form-card">
  <h3 style="margin:0 0 10px;">{_t("Add supply item")}</h3>
  <form method="post">
    <div class="grid">
      <label>{_t("Name")}<input name="name" required></label>
      <label>{_t("Category")}<input name="category"></label>
      <label>{_t("Unit")}<input name="unit" placeholder="pcs, packs, bottles"></label>
      <label>{_t("Min stock")}<input name="min_stock" type="number" step="0.01"></label>
      <label>{_t("Current stock")}<input name="current_stock" type="number" step="0.01"></label>
      <label>{_t("Storage location")}<input name="storage_location"></label>
    </div>
    <label style="display:block;margin-top:10px;">{_t("Notes")}
      <textarea name="notes" rows="2"></textarea>
    </label>
    <div style="margin-top:10px;">
      <button class="btn btn-primary" type="submit">{_t("Save")}</button>
    </div>
  </form>
</div>

<div class="table-card">
  <table class="tbl">
    <thead>
      <tr>
        <th>{_t("Item")}</th>
        <th>{_t("Category")}</th>
        <th>{_t("Stock")}</th>
        <th>{_t("Min")}</th>
        <th>{_t("Location")}</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows) if rows else f'<tr><td colspan="5" class="muted">{_t("No supply items yet.")}</td></tr>'}
    </tbody>
  </table>
</div>

</div>

<style>
.page-container{{max-width:1100px;margin:0 auto;padding:0 12px;}}
  .page-header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px; }}
  .muted {{ opacity:.75; font-size:13px; }}
  .btn-row {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.45); text-decoration:none; font-size:13px; cursor:pointer; background:transparent; color:inherit; }}
  .btn-primary {{ background: rgba(16,185,129,.12); }}
  .btn:hover {{ box-shadow: 0 6px 16px rgba(15,23,42,.12); }}
  .form-card, .table-card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; margin-bottom:12px; background: rgba(255,255,255,.92); }}
  body.dark-mode .form-card, body.dark-mode .table-card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  .grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:10px; }}
  label input, textarea {{ width:100%; margin-top:4px; padding:8px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.5); background:transparent; color:inherit; }}
  .tbl {{ width:100%; border-collapse: collapse; }}
  .tbl th, .tbl td {{ padding:10px 8px; border-bottom:1px solid rgba(148,163,184,.25); font-size:13px; }}
  .tbl th {{ text-align:left; font-size:12px; opacity:.75; }}
  .row-low td {{ background: rgba(239,68,68,.07); }}
  body.dark-mode .row-low td {{ background: rgba(239,68,68,.12); }}
</style>
"""
    return wrap_page(_t("Supplies"), "resources", body)


@resources_bp.route("/resources/supplies/<int:item_id>", methods=["GET", "POST"])
@login_required
def resources_supply_detail(item_id: int) -> str:
    tslug = _tenant_slug()
    banner = ""
    item = SupplyItem.query.filter_by(tenant_slug=tslug, id=item_id).first_or_404()

    action = (request.form.get("_action") or "").strip()
    if request.method == "POST" and action:
        qty_raw = (request.form.get("quantity") or "").strip()
        dept = (request.form.get("department") or "").strip() or None
        note = (request.form.get("note") or "").strip() or None
        try:
            qty = float(qty_raw)
        except Exception:
            qty = 0.0

        if qty <= 0:
            banner = _flash_banner(_t("Quantity must be greater than 0."), "err")
        else:
            if action == "receive":
                delta = qty
                mtype = "RECEIVE"
            elif action == "issue":
                delta = -qty
                mtype = "ISSUE"
            else:
                # adjust: allow +/- by a sign input
                sign = (request.form.get("sign") or "+").strip()
                delta = qty if sign != "-" else -qty
                mtype = "ADJUST"

            item.current_stock = float(item.current_stock or 0) + float(delta)
            mv = SupplyMovement(
                tenant_slug=tslug,
                item_id=item.id,
                movement_type=mtype,
                quantity=delta,
                unit=item.unit,
                department=dept,
                note=note,
            )
            db.session.add(mv)
            db.session.commit()
            return redirect(f"/resources/supplies/{item.id}")

    movements = SupplyMovement.query.filter_by(tenant_slug=tslug, item_id=item.id).order_by(SupplyMovement.occurred_at.desc()).limit(20).all()

    mv_rows = []
    for mv in movements:
        mv_rows.append(
            f"""
<tr>
  <td>{_h(mv.movement_type)}</td>
  <td>{_h(mv.quantity)}</td>
  <td>{_h(mv.department or "")}</td>
  <td>{_h(mv.note or "")}</td>
  <td>{_h(mv.occurred_at.strftime("%Y-%m-%d %H:%M"))}</td>
</tr>
"""
        )

    low = item.current_stock <= item.min_stock
    low_badge = f'<span class="pill pill-warn">{_t("LOW")}</span>' if low else ""

    body = f"""
<div class="page-container">
<div class="page-header">
  <div>
    <h2>{_h(item.name)} {low_badge}</h2>
    <div class="muted">{_t("Stock")}: <b>{_h(item.current_stock)} {_h(item.unit)}</b> • {_t("Min")}: {_h(item.min_stock)} {_h(item.unit)}</div>
  </div>
  <div class="btn-row">
    <a class="btn" href="/resources/supplies">← {_t("Back")}</a>
  </div>
</div>

{banner}

<div class="split">
  <div class="form-card">
    <h3 style="margin:0 0 10px;">{_t("Receive")}</h3>
    <form method="post">
      <input type="hidden" name="_action" value="receive">
      <div class="grid2">
        <label>{_t("Quantity")}<input name="quantity" type="number" step="0.01" required></label>
        <label>{_t("Department")}<input name="department"></label>
      </div>
      <label style="display:block;margin-top:10px;">{_t("Note")}<input name="note"></label>
      <div style="margin-top:10px;"><button class="btn btn-primary" type="submit">{_t("Receive")}</button></div>
    </form>
  </div>

  <div class="form-card">
    <h3 style="margin:0 0 10px;">{_t("Issue")}</h3>
    <form method="post">
      <input type="hidden" name="_action" value="issue">
      <div class="grid2">
        <label>{_t("Quantity")}<input name="quantity" type="number" step="0.01" required></label>
        <label>{_t("Department")}<input name="department"></label>
      </div>
      <label style="display:block;margin-top:10px;">{_t("Note")}<input name="note"></label>
      <div style="margin-top:10px;"><button class="btn" type="submit">{_t("Issue")}</button></div>
    </form>
  </div>
</div>

<div class="form-card">
  <h3 style="margin:0 0 10px;">{_t("Adjust")}</h3>
  <form method="post">
    <input type="hidden" name="_action" value="adjust">
    <div class="grid3">
      <label>{_t("Sign")}
        <select name="sign"><option value="+">+</option><option value="-">-</option></select>
      </label>
      <label>{_t("Quantity")}<input name="quantity" type="number" step="0.01" required></label>
      <label>{_t("Department")}<input name="department"></label>
    </div>
    <label style="display:block;margin-top:10px;">{_t("Note")}<input name="note"></label>
    <div style="margin-top:10px;"><button class="btn" type="submit">{_t("Adjust")}</button></div>
  </form>
</div>

<div class="table-card">
  <h3 style="margin:0 0 10px;">{_t("Recent movements")}</h3>
  <table class="tbl">
    <thead>
      <tr>
        <th>{_t("Type")}</th>
        <th>{_t("Qty")}</th>
        <th>{_t("Department")}</th>
        <th>{_t("Note")}</th>
        <th>{_t("When")}</th>
      </tr>
    </thead>
    <tbody>
      {''.join(mv_rows) if mv_rows else f'<tr><td colspan="5" class="muted">{_t("No movements yet.")}</td></tr>'}
    </tbody>
  </table>
</div>

</div>

<style>
.page-container{{max-width:1100px;margin:0 auto;padding:0 12px;}}
  .page-header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px; }}
  .muted {{ opacity:.75; font-size:13px; }}
  .btn-row {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.45); text-decoration:none; font-size:13px; cursor:pointer; background:transparent; color:inherit; }}
  .btn-primary {{ background: rgba(16,185,129,.12); }}
  .btn:hover {{ box-shadow: 0 6px 16px rgba(15,23,42,.12); }}
  .form-card, .table-card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; margin-bottom:12px; background: rgba(255,255,255,.92); }}
  body.dark-mode .form-card, body.dark-mode .table-card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  .grid2 {{ display:grid; grid-template-columns: 1fr 1fr; gap:10px; }}
  .grid3 {{ display:grid; grid-template-columns: 120px 1fr 1fr; gap:10px; }}
  @media (max-width: 900px) {{ .grid3 {{ grid-template-columns: 1fr; }} }}
  label input, label select {{ width:100%; margin-top:4px; padding:8px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.5); background:transparent; color:inherit; }}
  .tbl {{ width:100%; border-collapse: collapse; }}
  .tbl th, .tbl td {{ padding:10px 8px; border-bottom:1px solid rgba(148,163,184,.25); font-size:13px; vertical-align: top; }}
  .tbl th {{ text-align:left; font-size:12px; opacity:.75; }}
  .pill {{ display:inline-flex; padding:3px 10px; border-radius:999px; border:1px solid rgba(148,163,184,.45); font-size:12px; opacity:.85; }}
  .pill-warn {{ border-color: rgba(239,68,68,.6); }}
  .split {{ display:grid; grid-template-columns: 1fr 1fr; gap:12px; }}
  @media (max-width: 900px) {{ .split {{ grid-template-columns: 1fr; }} }}
  .banner {{ padding:10px 12px; border-radius:12px; border:1px solid rgba(148,163,184,.4); margin-bottom:12px; }}
  .banner-err {{ border-color: rgba(239,68,68,.6); }}
</style>
"""
    return wrap_page(_t("Supply"), "resources", body)


@resources_bp.route("/resources/requests", methods=["GET", "POST"])
@login_required
def resources_requests() -> str:
    tslug = _tenant_slug()
    banner = ""

    if request.method == "POST":
        dept = (request.form.get("department") or "").strip()
        needed_date = (request.form.get("needed_date") or "").strip()
        if not dept or not needed_date:
            banner = _flash_banner(_t("Department and date are required."), "err")
        else:
            req = ResourceRequest(
                tenant_slug=tslug,
                requested_by=(getattr(current_user, "username", None) or getattr(current_user, "email", None) or "user"),
                department=dept,
                needed_date=needed_date,
                needed_start_time=(request.form.get("needed_start_time") or "").strip() or None,
                needed_end_time=(request.form.get("needed_end_time") or "").strip() or None,
                purpose=(request.form.get("purpose") or "").strip() or None,
                event_title=(request.form.get("event_title") or "").strip() or None,
                status="SUBMITTED",
            )
            db.session.add(req)
            db.session.flush()

            log = ResourceRequestLog(
                tenant_slug=tslug,
                request_id=req.id,
                action="SUBMITTED",
                actor=req.requested_by,
                note=None,
            )
            db.session.add(log)
            db.session.commit()
            return redirect("/resources/requests")

    status = (request.args.get("status") or "").strip().upper() or "SUBMITTED"
    q = ResourceRequest.query.filter_by(tenant_slug=tslug)
    if status != "ALL":
        q = q.filter_by(status=status)
    reqs = q.order_by(ResourceRequest.created_at.desc()).limit(60).all()

    rows = []
    for r in reqs:
        rows.append(
            f"""
<tr>
  <td><a href="/resources/requests/{r.id}">#{r.id}</a></td>
  <td>{_h(r.department)}</td>
  <td>{_h(r.needed_date)} {_h(r.needed_start_time or "")}-{_h(r.needed_end_time or "")}</td>
  <td>{_h(r.status)}</td>
  <td>{_h(r.requested_by)}</td>
</tr>
"""
        )

    body = f"""
<div class="page-container">
<div class="page-header">
  <div>
    <h2>{_t("Requests")}</h2>
    <div class="muted">{_t("Request assets or supplies for a service/event. Approvals & fulfillment can be added next.")}</div>
  </div>
  <div class="btn-row">
    <a class="btn" href="/resources/summary">← {_t("Back")}</a>
    <a class="btn" href="/resources/requests?status=SUBMITTED">{_t("Submitted")}</a>
    <a class="btn" href="/resources/requests?status=APPROVED">{_t("Approved")}</a>
    <a class="btn" href="/resources/requests?status=ALL">{_t("All")}</a>
  </div>
</div>

{banner}

<div class="form-card">
  <h3 style="margin:0 0 10px;">{_t("New request")}</h3>
  <form method="post">
    <div class="grid">
      <label>{_t("Department")}<input name="department" required></label>
      <label>{_t("Date")}<input name="needed_date" placeholder="YYYY-MM-DD" required></label>
      <label>{_t("Start")}<input name="needed_start_time" placeholder="HH:MM"></label>
      <label>{_t("End")}<input name="needed_end_time" placeholder="HH:MM"></label>
      <label style="grid-column: 1 / -1;">{_t("Event title")}<input name="event_title"></label>
      <label style="grid-column: 1 / -1;">{_t("Purpose")}<input name="purpose"></label>
    </div>
    <div style="margin-top:10px;">
      <button class="btn btn-primary" type="submit">{_t("Submit")}</button>
    </div>
  </form>
</div>

<div class="table-card">
  <table class="tbl">
    <thead>
      <tr>
        <th>{_t("ID")}</th>
        <th>{_t("Department")}</th>
        <th>{_t("When")}</th>
        <th>{_t("Status")}</th>
        <th>{_t("Requested by")}</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows) if rows else f'<tr><td colspan="5" class="muted">{_t("No requests yet.")}</td></tr>'}
    </tbody>
  </table>
</div>

</div>

<style>
.page-container{{max-width:1100px;margin:0 auto;padding:0 12px;}}
  .page-header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px; }}
  .muted {{ opacity:.75; font-size:13px; }}
  .btn-row {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.45); text-decoration:none; font-size:13px; cursor:pointer; background:transparent; color:inherit; }}
  .btn-primary {{ background: rgba(16,185,129,.12); }}
  .btn:hover {{ box-shadow: 0 6px 16px rgba(15,23,42,.12); }}
  .form-card, .table-card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; margin-bottom:12px; background: rgba(255,255,255,.92); }}
  body.dark-mode .form-card, body.dark-mode .table-card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  .grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:10px; }}
  label input {{ width:100%; margin-top:4px; padding:8px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.5); background:transparent; color:inherit; }}
  .tbl {{ width:100%; border-collapse: collapse; }}
  .tbl th, .tbl td {{ padding:10px 8px; border-bottom:1px solid rgba(148,163,184,.25); font-size:13px; }}
  .tbl th {{ text-align:left; font-size:12px; opacity:.75; }}
  .banner {{ padding:10px 12px; border-radius:12px; border:1px solid rgba(148,163,184,.4); margin-bottom:12px; }}
  .banner-err {{ border-color: rgba(239,68,68,.6); }}
</style>
"""
    return wrap_page(_t("Requests"), "resources", body)


@resources_bp.route("/resources/requests/<int:req_id>", methods=["GET"])
@login_required
def resources_request_detail(req_id: int) -> str:
    tslug = _tenant_slug()
    r = ResourceRequest.query.filter_by(tenant_slug=tslug, id=req_id).first_or_404()
    logs = ResourceRequestLog.query.filter_by(tenant_slug=tslug, request_id=r.id).order_by(ResourceRequestLog.created_at.desc()).limit(20).all()

    log_rows = []
    for lg in logs:
        log_rows.append(
            f"""
<tr>
  <td>{_h(lg.action)}</td>
  <td>{_h(lg.actor)}</td>
  <td>{_h(lg.note or "")}</td>
  <td>{_h(lg.created_at.strftime("%Y-%m-%d %H:%M"))}</td>
</tr>
"""
        )

    body = f"""
<div class="page-container">
<div class="page-header">
  <div>
    <h2>{_t("Request")} #{r.id}</h2>
    <div class="muted">{_t("Department")}: <b>{_h(r.department)}</b> • {_t("Date")}: <b>{_h(r.needed_date)}</b> • {_t("Status")}: <b>{_h(r.status)}</b></div>
  </div>
  <div class="btn-row">
    <a class="btn" href="/resources/requests">← {_t("Back")}</a>
  </div>
</div>

<div class="form-card">
  <div class="grid">
    <div><div class="muted">{_t("Requested by")}</div><div><b>{_h(r.requested_by)}</b></div></div>
    <div><div class="muted">{_t("Time")}</div><div><b>{_h(r.needed_start_time or "—")}</b> - <b>{_h(r.needed_end_time or "—")}</b></div></div>
    <div><div class="muted">{_t("Event")}</div><div><b>{_h(r.event_title or "—")}</b></div></div>
    <div style="grid-column:1/-1;"><div class="muted">{_t("Purpose")}</div><div><b>{_h(r.purpose or "—")}</b></div></div>
  </div>
</div>

<div class="table-card">
  <h3 style="margin:0 0 10px;">{_t("Activity")}</h3>
  <table class="tbl">
    <thead>
      <tr>
        <th>{_t("Action")}</th>
        <th>{_t("Actor")}</th>
        <th>{_t("Note")}</th>
        <th>{_t("When")}</th>
      </tr>
    </thead>
    <tbody>
      {''.join(log_rows) if log_rows else f'<tr><td colspan="4" class="muted">{_t("No activity yet.")}</td></tr>'}
    </tbody>
  </table>
</div>

</div>

<style>
.page-container{{max-width:1100px;margin:0 auto;padding:0 12px;}}
  .page-header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px;}}
  .muted {{ opacity:.75; font-size:13px; }}
  .btn-row {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 10px; border-radius:10px; border:1px solid rgba(148,163,184,.45); text-decoration:none; font-size:13px; cursor:pointer; background:transparent; color:inherit; }}
  .btn:hover {{ box-shadow: 0 6px 16px rgba(15,23,42,.12); }}
  .form-card, .table-card {{ border:1px solid rgba(148,163,184,.35); border-radius:14px; padding:14px; margin-bottom:12px; background: rgba(255,255,255,.92); }}
  body.dark-mode .form-card, body.dark-mode .table-card {{ background: rgba(2,6,23,.45); border-color: rgba(51,65,85,.9); }}
  .grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:10px; }}
  .tbl {{ width:100%; border-collapse: collapse; }}
  .tbl th, .tbl td {{ padding:10px 8px; border-bottom:1px solid rgba(148,163,184,.25); font-size:13px; vertical-align: top; }}
  .tbl th {{ text-align:left; font-size:12px; opacity:.75; }}
</style>
"""
    return wrap_page(_t("Request"), "resources", body)
