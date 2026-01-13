# backend/churchops/routes/settings.py
#
# NOTE:
# ChurchOps currently uses backend/churchops/routes/access_settings.py
# for the active Access Control UI at:
#   /settings/access-control
#
# This module keeps a legacy endpoint for troubleshooting without
# conflicting with the active route.

from __future__ import annotations

from flask import Blueprint, redirect, url_for
from flask_login import login_required, current_user


settings_bp = Blueprint("settings", __name__)


@settings_bp.route("/settings/access-control-legacy", methods=["GET"])
@login_required
def access_control_legacy_redirect():
    """Legacy endpoint. Redirect to the active Access Control page."""
    return redirect(url_for("access_settings.access_control_settings"))
