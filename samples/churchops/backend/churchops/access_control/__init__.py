# backend/churchops/access_control/__init__.py

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

# permissions.json – used by the Settings / Access Control UI
PERMISSIONS_FILE = BASE_DIR / "permissions.json"

# access_control.json – (optional) extra config for future use
AC_FILE = BASE_DIR / "access_control.json"

# ---------------------------------------------------------------------------
# Default permissions (if permissions.json does not exist / is broken)
# ---------------------------------------------------------------------------

DEFAULT_PERMISSIONS: Dict[str, Dict[str, Dict[str, bool]]] = {
    "admin": {
        "attendance":  {"view": True, "edit": True},
        "collections": {"view": True, "edit": True},
        "expenses":    {"view": True, "edit": True},
        "fellowships": {"view": True, "edit": True},
        "settings":    {"view": True, "edit": True},
        "followups":   {"view": True, "edit": True},
        "volunteers":  {"view": True, "edit": True},
    },
    "pastor": {
        "attendance":  {"view": True, "edit": False},
        "collections": {"view": True, "edit": False},
        "expenses":    {"view": False, "edit": False},
        "fellowships": {"view": True, "edit": False},
        "settings":    {"view": False, "edit": False},
        "followups":   {"view": True, "edit": False},
        "volunteers":  {"view": True, "edit": False},
    },
    # Departments live under PERMISSIONS["departments"], populated by the UI.
}

# ---------------------------------------------------------------------------
# Load / save PERMISSIONS
# ---------------------------------------------------------------------------

try:
    with PERMISSIONS_FILE.open("r", encoding="utf-8") as f:
        PERMISSIONS: Dict[str, Dict[str, Dict[str, bool]]] = json.load(f)
except Exception:
    PERMISSIONS = DEFAULT_PERMISSIONS.copy()


def save_permissions() -> None:
    """Write PERMISSIONS dict to permissions.json."""
    with PERMISSIONS_FILE.open("w", encoding="utf-8") as f:
        json.dump(PERMISSIONS, f, indent=2)


# ---------------------------------------------------------------------------
# access_control.json loader (for future)
# ---------------------------------------------------------------------------

_access_control_cache: Dict[str, Any] | None = None


def load_access_control() -> Dict[str, Any]:
    """
    Load & cache access_control.json.

    If the file does not exist or is invalid, returns {}.
    """
    global _access_control_cache

    if _access_control_cache is not None:
        return _access_control_cache

    if not AC_FILE.exists():
        _access_control_cache = {}
        return _access_control_cache

    try:
        with AC_FILE.open("r", encoding="utf-8") as f:
            _access_control_cache = json.load(f)
    except Exception:
        _access_control_cache = {}

    return _access_control_cache


# ---------------------------------------------------------------------------
# Re-export decorator so callers use: from churchops.access_control import permission_required
# ---------------------------------------------------------------------------

from .permissions import permission_required  # noqa: F401