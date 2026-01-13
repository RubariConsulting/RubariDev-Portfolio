# backend/churchops/models_resources.py

from __future__ import annotations

from datetime import datetime
from typing import Optional

from .models import db


class Asset(db.Model):
    __tablename__ = "assets"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(120), nullable=False, default="General", index=True)
    asset_tag = db.Column(db.String(80), nullable=True, index=True)
    serial_number = db.Column(db.String(120), nullable=True)
    location = db.Column(db.String(160), nullable=True)
    custodian = db.Column(db.String(160), nullable=True)

    purchase_date = db.Column(db.String(20), nullable=True)  # YYYY-MM-DD
    purchase_cost = db.Column(db.Float, nullable=True)

    condition = db.Column(db.String(40), nullable=False, default="Good")  # Good/Fair/Poor
    status = db.Column(db.String(40), nullable=False, default="AVAILABLE", index=True)  # AVAILABLE/IN_USE/UNDER_REPAIR/MISSING/RETIRED
    notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<Asset {self.id} {self.name}>"


class AssetCheckout(db.Model):
    __tablename__ = "asset_checkouts"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    asset_id = db.Column(db.Integer, nullable=False, index=True)

    checked_out_to = db.Column(db.String(160), nullable=False)
    purpose = db.Column(db.String(255), nullable=True)

    needed_date = db.Column(db.String(20), nullable=True)  # YYYY-MM-DD
    start_time = db.Column(db.String(10), nullable=True)   # HH:MM
    end_time = db.Column(db.String(10), nullable=True)     # HH:MM

    checked_out_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    due_back_at = db.Column(db.DateTime, nullable=True)
    checked_in_at = db.Column(db.DateTime, nullable=True)

    status = db.Column(db.String(20), nullable=False, default="OUT", index=True)  # OUT/RETURNED

    request_id = db.Column(db.Integer, nullable=True)
    request_line_id = db.Column(db.Integer, nullable=True)

    def __repr__(self) -> str:
        return f"<AssetCheckout {self.id} asset={self.asset_id} status={self.status}>"


class AssetMaintenance(db.Model):
    __tablename__ = "asset_maintenance"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    asset_id = db.Column(db.Integer, nullable=False, index=True)

    issue = db.Column(db.String(255), nullable=False)
    action_taken = db.Column(db.Text, nullable=True)
    vendor = db.Column(db.String(160), nullable=True)
    cost = db.Column(db.Float, nullable=True)

    opened_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    closed_at = db.Column(db.DateTime, nullable=True)

    status = db.Column(db.String(20), nullable=False, default="OPEN", index=True)  # OPEN/CLOSED
    request_id = db.Column(db.Integer, nullable=True)

    def __repr__(self) -> str:
        return f"<AssetMaintenance {self.id} asset={self.asset_id} status={self.status}>"


class SupplyItem(db.Model):
    __tablename__ = "supply_items"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(120), nullable=False, default="General", index=True)
    unit = db.Column(db.String(40), nullable=False, default="pcs")
    min_stock = db.Column(db.Float, nullable=False, default=0.0)
    current_stock = db.Column(db.Float, nullable=False, default=0.0)
    storage_location = db.Column(db.String(160), nullable=True)
    notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<SupplyItem {self.id} {self.name}>"


class SupplyMovement(db.Model):
    __tablename__ = "supply_movements"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    item_id = db.Column(db.Integer, nullable=False, index=True)

    movement_type = db.Column(db.String(20), nullable=False, index=True)  # RECEIVE/ISSUE/ADJUST
    quantity = db.Column(db.Float, nullable=False)  # + receive, - issue, +/- adjust
    unit = db.Column(db.String(40), nullable=True)
    department = db.Column(db.String(160), nullable=True)
    note = db.Column(db.Text, nullable=True)

    occurred_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    request_id = db.Column(db.Integer, nullable=True)
    request_line_id = db.Column(db.Integer, nullable=True)

    def __repr__(self) -> str:
        return f"<SupplyMovement {self.id} item={self.item_id} {self.movement_type} {self.quantity}>"


class ResourceRequest(db.Model):
    __tablename__ = "resource_requests"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)

    requested_by = db.Column(db.String(160), nullable=False)
    department = db.Column(db.String(160), nullable=False)

    needed_date = db.Column(db.String(20), nullable=False)  # YYYY-MM-DD
    needed_start_time = db.Column(db.String(10), nullable=True)
    needed_end_time = db.Column(db.String(10), nullable=True)

    purpose = db.Column(db.Text, nullable=True)
    event_title = db.Column(db.String(255), nullable=True)

    status = db.Column(db.String(20), nullable=False, default="SUBMITTED", index=True)
    decision_note = db.Column(db.Text, nullable=True)

    approved_by = db.Column(db.String(160), nullable=True)
    approved_at = db.Column(db.DateTime, nullable=True)
    rejected_by = db.Column(db.String(160), nullable=True)
    rejected_at = db.Column(db.DateTime, nullable=True)

    fulfilled_by = db.Column(db.String(160), nullable=True)
    fulfilled_at = db.Column(db.DateTime, nullable=True)

    closed_by = db.Column(db.String(160), nullable=True)
    closed_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<ResourceRequest {self.id} status={self.status}>"


class ResourceRequestLine(db.Model):
    __tablename__ = "resource_request_lines"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)
    request_id = db.Column(db.Integer, nullable=False, index=True)

    line_type = db.Column(db.String(10), nullable=False)  # ASSET / SUPPLY
    asset_id = db.Column(db.Integer, nullable=True)
    item_id = db.Column(db.Integer, nullable=True)

    quantity = db.Column(db.Float, nullable=True)
    unit = db.Column(db.String(40), nullable=True)

    note = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="PENDING", index=True)  # PENDING/ISSUED/RETURNED/CANCELLED

    issued_at = db.Column(db.DateTime, nullable=True)
    returned_at = db.Column(db.DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<ResourceRequestLine {self.id} type={self.line_type} status={self.status}>"


class ResourceRequestLog(db.Model):
    __tablename__ = "resource_request_log"

    id = db.Column(db.Integer, primary_key=True)
    tenant_slug = db.Column(db.String(80), nullable=False, index=True)
    request_id = db.Column(db.Integer, nullable=False, index=True)

    action = db.Column(db.String(30), nullable=False)
    actor = db.Column(db.String(160), nullable=False)
    note = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<ResourceRequestLog {self.id} req={self.request_id} {self.action}>"
