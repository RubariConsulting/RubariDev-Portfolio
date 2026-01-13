# backend/churchops/tenant_storage.py

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import current_app, g, session


# -------------------------------------------------
# Key -> filename mapping (CANONICAL)
# Must match how overview.py and other routes call tenant_storage
# -------------------------------------------------
KEY_TO_FILE: Dict[str, str] = {
    "collections": "collections_data.json",
    "expenses": "expenses_data.json",
    "attendance": "attendance_data.json",
    "followups": "followups_data.json",
    "directory": "directory_data.json",
    "programs": "programs_data.json",
    "epics": "epics_data.json",
    "stories": "stories_data.json",
    "tasks": "tasks_data.json",
    "program_reviews": "program_reviews.json",
    "permissions": "permissions.json",
    "docs": "docs_data.json",
    "spaces": "spaces_data.json",
}


def _safe_int(v: Any) -> Optional[int]:
    try:
        if v is None:
            return None
        if isinstance(v, int):
            return v
        s = str(v).strip()
        if s.isdigit():
            return int(s)
    except Exception:
        return None
    return None


def get_active_tenant_id(session=session, current_user=None) -> Optional[int]:
    """
    Active tenant id comes from session.
    admin.py sets both tenant_id and active_tenant_id.
    """
    try:
        tid = session.get("tenant_id")
        if tid is None:
            tid = session.get("active_tenant_id")
        return _safe_int(tid)
    except Exception:
        return None


def set_active_tenant_id(session=session, current_user=None, tenant_id: int | None = None) -> None:
    """
    Sets active tenant id in session (and keeps both keys for compatibility).
    """
    if tenant_id is None:
        session.pop("tenant_id", None)
        session.pop("active_tenant_id", None)
        session.modified = True
        return

    tid = int(tenant_id)
    session["tenant_id"] = tid
    session["active_tenant_id"] = tid
    session.modified = True


def _tenant_slug_from_db(tenant_id: int) -> Optional[str]:
    """
    Map tenant_id -> Tenant.slug using DB.
    Lazy import to avoid circulars.
    """
    try:
        from churchops.models import Tenant  # type: ignore

        t = Tenant.query.get(int(tenant_id))
        if t and getattr(t, "slug", None):
            return str(t.slug).strip().lower()
    except Exception:
        return None
    return None


def get_tenant_slug() -> str:
    """
    Tenant slug resolution priority:
      1) g.tenant_slug
      2) session["tenant_slug"] (optional)
      3) session tenant_id -> DB -> slug
      4) fallback "demo"
    """
    try:
        slug = getattr(g, "tenant_slug", None)
        if slug:
            return str(slug).strip().lower()
    except Exception:
        pass

    try:
        sslug = session.get("tenant_slug")
        if isinstance(sslug, str) and sslug.strip():
            return sslug.strip().lower()
    except Exception:
        pass

    tid = get_active_tenant_id(session=session)
    if tid:
        slug = _tenant_slug_from_db(tid)
        if slug:
            return slug

    return "demo"


def get_tenant_base_dir() -> Path:
    """
    instance/tenants/<tenant_slug>/
    """
    try:
        instance_dir = Path(current_app.instance_path)
    except Exception:
        instance_dir = Path("instance")

    tenant_dir = instance_dir / "tenants" / get_tenant_slug()
    tenant_dir.mkdir(parents=True, exist_ok=True)
    return tenant_dir


def tenant_file(filename: str) -> Path:
    return get_tenant_base_dir() / filename


def _key_to_filename(key: str) -> str:
    k = (key or "").strip().lower()
    return KEY_TO_FILE.get(k, f"{k}.json")


# -------------------------------------------------
# Low-level JSON helpers
# -------------------------------------------------
def load_json_list(filename: str) -> List[dict[str, Any]]:
    path = tenant_file(filename)
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_json_list(filename: str, records: List[dict[str, Any]]) -> None:
    path = tenant_file(filename)
    with path.open("w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


def load_json_dict(filename: str) -> Dict[str, Any]:
    path = tenant_file(filename)
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_json_dict(filename: str, obj: Dict[str, Any]) -> None:
    path = tenant_file(filename)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


# -------------------------------------------------
# API expected by your routes (overview.py adapters)
# -------------------------------------------------
def read_list(key: str) -> List[Dict[str, Any]]:
    return load_json_list(_key_to_filename(key))


def write_list(key: str, records: List[Dict[str, Any]]) -> None:
    save_json_list(_key_to_filename(key), records)


def read_dict(key: str) -> Dict[str, Any]:
    return load_json_dict(_key_to_filename(key))


def write_dict(key: str, obj: Dict[str, Any]) -> None:
    save_json_dict(_key_to_filename(key), obj)


# aliases that your adapters might try
load_list = read_list
get_list = read_list
read_json_list = read_list
load_json_list_by_key = read_list

load_dict = read_dict
get_dict = read_dict
read_json_dict = read_dict
read_json = read_dict
load_json = read_dict
get_json = read_dict