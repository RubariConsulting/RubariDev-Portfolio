# backend/churchops/models_resources.py

from __future__ import annotations

from datetime import datetime
from typing import Optional

from churchops.models import db


# -------------------------------------------------------------------
# Resources (Assets + Supplies + Requests)
# SQLite/SQLAlchemy models. Tables are created by db.create_all()
# inside churchops/__init__.py (_ensure_schema_and_seed).
# -------------------------------------------------------------------


class Asset(db.Model):
    __tablename__ = "assets"

    id = db.Column(db.Integer, primary_key=True)

    # Tenant safety (even if you later use a shared DB)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(120), nullable=True)
    tag = db.Column(db.String(120), nullable=True, index=True)  # barcode / label / internal tag
    serial_number = db.Column(db.String(160), nullable=True)

    location = db.Column(db.String(160), nullable=True)
    custodian = db.Column(db.String(160), nullable=True)

    purchase_date = db.Column(db.Date, nullable=True)
    purchase_cost = db.Column(db.Float, nullable=True)

    condition = db.Column(db.String(80), nullable=False, default="Good")  # Good/Fair/Poor
    status = db.Column(db.String(40), nullable=False, default="AVAILABLE")  # AVAILABLE/IN_USE/RETIRED

    notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class AssetCheckout(db.Model):
    __tablename__ = "asset_checkouts"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False, index=True)
    checked_out_to = db.Column(db.String(160), nullable=True)  # person / department
    purpose = db.Column(db.String(240), nullable=True)

    checked_out_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    due_back_at = db.Column(db.DateTime, nullable=True)

    returned_at = db.Column(db.DateTime, nullable=True)
    return_notes = db.Column(db.Text, nullable=True)

    # Relationships (optional usage in queries)
    asset = db.relationship("Asset", backref=db.backref("checkouts", lazy=True))


class AssetMaintenance(db.Model):
    __tablename__ = "asset_maintenance"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    details = db.Column(db.Text, nullable=True)

    status = db.Column(db.String(40), nullable=False, default="OPEN")  # OPEN/CLOSED
    opened_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    closed_at = db.Column(db.DateTime, nullable=True)

    cost = db.Column(db.Float, nullable=True)
    vendor = db.Column(db.String(160), nullable=True)

    asset = db.relationship("Asset", backref=db.backref("maintenance", lazy=True))


class SupplyItem(db.Model):
    __tablename__ = "supply_items"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(120), nullable=True)
    unit = db.Column(db.String(40), nullable=True)  # pcs, boxes, litres, etc.

    location = db.Column(db.String(160), nullable=True)

    min_stock = db.Column(db.Float, nullable=False, default=0.0)
    current_stock = db.Column(db.Float, nullable=False, default=0.0)

    notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class SupplyMovement(db.Model):
    __tablename__ = "supply_movements"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    item_id = db.Column(db.Integer, db.ForeignKey("supply_items.id"), nullable=False, index=True)

    # RECEIVE / ISSUE / ADJUST
    movement_type = db.Column(db.String(20), nullable=False)

    qty = db.Column(db.Float, nullable=False)
    note = db.Column(db.String(240), nullable=True)
    moved_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    item = db.relationship("SupplyItem", backref=db.backref("movements", lazy=True))


class ResourceRequest(db.Model):
    __tablename__ = "resource_requests"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    requested_by = db.Column(db.String(160), nullable=True)
    department = db.Column(db.String(160), nullable=True)
    purpose = db.Column(db.String(240), nullable=True)

    needed_from = db.Column(db.DateTime, nullable=True)
    needed_to = db.Column(db.DateTime, nullable=True)

    status = db.Column(db.String(30), nullable=False, default="DRAFT")
    # DRAFT/SUBMITTED/APPROVED/REJECTED/FULFILLED/CLOSED

    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class ResourceRequestLine(db.Model):
    __tablename__ = "resource_request_lines"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    request_id = db.Column(db.Integer, db.ForeignKey("resource_requests.id"), nullable=False, index=True)

    # ASSET or SUPPLY
    line_type = db.Column(db.String(10), nullable=False)

    asset_id = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=True, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey("supply_items.id"), nullable=True, index=True)

    qty = db.Column(db.Float, nullable=True)  # for supplies
    note = db.Column(db.String(240), nullable=True)

    status = db.Column(db.String(30), nullable=False, default="PENDING")
    # PENDING/APPROVED/REJECTED/FULFILLED/RETURNED

    request = db.relationship("ResourceRequest", backref=db.backref("lines", lazy=True))
    asset = db.relationship("Asset", lazy=True)
    item = db.relationship("SupplyItem", lazy=True)


class ResourceRequestLog(db.Model):
    __tablename__ = "resource_request_log"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    request_id = db.Column(db.Integer, db.ForeignKey("resource_requests.id"), nullable=False, index=True)

    action = db.Column(db.String(40), nullable=False)  # SUBMITTED/APPROVED/REJECTED/FULFILLED/CLOSED/NOTE
    actor = db.Column(db.String(160), nullable=True)
    note = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    request = db.relationship("ResourceRequest", backref=db.backref("log", lazy=True))


__all__ = [
    "Asset",
    "AssetCheckout",
    "AssetMaintenance",
    "SupplyItem",
    "SupplyMovement",
    "ResourceRequest",
    "ResourceRequestLine",
    "ResourceRequestLog",
]
