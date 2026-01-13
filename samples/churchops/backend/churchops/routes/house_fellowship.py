# backend/churchops/routes/house_fellowship.py

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from flask import Blueprint, request, jsonify, abort
from flask_login import login_required, current_user

from churchops.access_control import permission_required
from churchops.services.csv_export import export_json_to_csv_response
from churchops.layout import build_nav

# ✅ Blueprint name matches __init__.py import
house_fellowship_bp = Blueprint("house_fellowship", __name__)

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_FILE = BASE_DIR / "house_fellowships_data.json"


# ----------------- Data loading -----------------


def load_fellowships() -> list[dict]:
    """
    Load house fellowship locations from JSON if available.
    Expected JSON structure: list of objects:
      {
        "name": "HF – East Side",
        "address": "123 Main St, Saint John, NB",
        "lat": 45.27,
        "lon": -66.04
      }
    If the file is missing, returns a small built-in sample.
    """
    if DATA_FILE.exists():
        try:
            with DATA_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass

    # Fallback sample data – adjust as you like
    return [
        {
            "name": "HF – East Side",
            "address": "123 Example St, Saint John, NB",
            "lat": 45.274,
            "lon": -66.037,
        },
        {
            "name": "HF – North End",
            "address": "456 Sample Ave, Saint John, NB",
            "lat": 45.290,
            "lon": -66.070,
        },
        {
            "name": "HF – West Side",
            "address": "789 Demo Rd, Saint John, NB",
            "lat": 45.251,
            "lon": -66.114,
        },
    ]


# ----------------- Geo helpers -----------------


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Great-circle distance between two points on the Earth (km).
    """
    r = 6371.0  # Earth radius in km
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def geocode_address_mapbox(query: str):
    """
    Geocode the given address using Mapbox.
    Returns (lat, lon, place_name) or None if not found / no token.
    """
    token = os.environ.get("MAPBOX_TOKEN")
    if not token or not query:
        return None

    params = {
        "access_token": token,
        "limit": 1,
    }
    url = (
        "https://api.mapbox.com/geocoding/v5/mapbox.places/"
        + urlencode({"": query})[1:]
        + ".json?"
        + urlencode(params)
    )

    try:
        with urlopen(url, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except Exception:
        return None

    features = data.get("features") or []
    if not features:
        return None

    first = features[0]
    coords = first.get("center") or []
    if len(coords) != 2:
        return None

    lon, lat = coords[0], coords[1]
    place_name = first.get("place_name", query)
    return lat, lon, place_name


# ----------------- API endpoint -----------------


@house_fellowship_bp.route("/fellowships/api/nearest")
def api_nearest_house_fellowship():
    """
    JSON API: given ?q=<address>, return the nearest house fellowship.
    """
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"ok": False, "error": "Missing address parameter ?q="}), 400

    geo = geocode_address_mapbox(q)
    if geo is None:
        return jsonify({"ok": False, "error": "Could not geocode address"}), 400

    lat, lon, resolved = geo
    fellowships = load_fellowships()

    if not fellowships:
        return jsonify({"ok": False, "error": "No house fellowships defined"}), 500

    best = None
    best_dist = None
    for hf in fellowships:
        hf_lat = hf.get("lat")
        hf_lon = hf.get("lon")
        if hf_lat is None or hf_lon is None:
            continue
        dist = haversine_km(lat, lon, float(hf_lat), float(hf_lon))
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best = hf

    if best is None:
        return jsonify({"ok": False, "error": "No valid HF coordinates"}), 500

    return jsonify(
        {
            "ok": True,
            "input": q,
            "resolved_address": resolved,
            "nearest": {
                "name": best.get("name", ""),
                "address": best.get("address", ""),
                "distance_km": round(best_dist or 0, 2),
            },
        }
    )


# ----------------- Page (UI) -----------------


def _ensure_can_view_house_fellowship_attendance():
    if not (
        current_user.is_authenticated
        and (
            current_user.is_admin
            or current_user.is_pastor
            or getattr(current_user, "is_house_fellowship_leader", False)
        )
    ):
        abort(403)


@house_fellowship_bp.route("/fellowships/locator", methods=["GET"])
@login_required
@permission_required("fellowships", "view")
def fellowship_locator_page():
    """
    UI page: type an address, see nearest house fellowship.
    """
    _ensure_can_view_house_fellowship_attendance()
    nav_html = build_nav(active="fellowships")
    fellowships = load_fellowships()

    hf_list_html = ""
    for hf in fellowships:
        hf_list_html += f"""
          <li class="hf-item">
            <div class="hf-name">{hf.get('name', '')}</div>
            <div class="hf-address">{hf.get('address', '')}</div>
          </li>
        """

    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>House Fellowship Locator – ChurchOps</title>
  <link rel="stylesheet" href="/static/style.css?v=4">
</head>
<body>
  {nav_html}
  <div class="page-container page-hf-locator">
    <div class="container">
      <h1>House Fellowship Locator</h1>
      <p class="subtitle">
        Enter your address and we will show you the nearest house fellowship location.
      </p>

      <div class="columns">
        <div class="panel">
          <div class="form-row">
            <label class="field-label" for="hf-search-input">Your address</label>
            <input
              type="text"
              id="hf-search-input"
              placeholder="Start typing your address..."
              autocomplete="street-address"
            />
          </div>
          <p class="page-footnote">
            Start typing your address. As you pause, we’ll look it up and show the
            closest house fellowship below.
          </p>

          <div id="hf-result" class="hf-result hf-result-empty">
            <p class="hf-placeholder">
              No address searched yet. Begin typing above to find the closest fellowship.
            </p>
          </div>
        </div>

        <div class="panel">
          <h2>All House Fellowships</h2>
          <p class="subtitle">These are the locations configured for this parish.</p>
          <ul class="hf-list">
            {hf_list_html or "<li>No house fellowships defined yet.</li>"}
          </ul>
        </div>
      </div>

      <p class="page-footnote">
        This tool uses Mapbox for address lookup. Distances are approximate and for guidance only.
      </p>
    </div>
  </div>

  <script>
  (function() {{
    const input = document.getElementById("hf-search-input");
    const resultEl = document.getElementById("hf-result");
    if (!input || !resultEl) return;

    let typingTimer = null;
    const TYPING_DELAY = 700;

    function setLoading() {{
      resultEl.classList.remove("hf-result-empty");
      resultEl.innerHTML = "<p>Looking up address...</p>";
    }}

    function setError(msg) {{
      resultEl.classList.remove("hf-result-empty");
      resultEl.innerHTML = "<p style='color:#b91c1c; font-size:13px;'>" + msg + "</p>";
    }}

    function setNearest(data) {{
      if (!data || !data.ok || !data.nearest) {{
        setError("Could not find a house fellowship for that address.");
        return;
      }}
      const hf = data.nearest;
      resultEl.classList.remove("hf-result-empty");
      resultEl.innerHTML = `
        <div class="hf-nearest-card">
          <div class="hf-nearest-label">Nearest house fellowship to:</div>
          <div class="hf-input-address">${{data.resolved_address || data.input}}</div>
          <div class="hf-nearest-name">${{hf.name || "Unnamed fellowship"}}</div>
          <div class="hf-nearest-address">${{hf.address || ""}}</div>
          <div class="hf-nearest-distance">
            Approx. distance: <strong>${{hf.distance_km}} km</strong>
          </div>
        </div>
      `;
    }}

    async function lookupNearest(address) {{
      if (!address || address.trim().length < 5) {{
        resultEl.classList.add("hf-result-empty");
        resultEl.innerHTML = "<p class='hf-placeholder'>Keep typing your address to search…</p>";
        return;
      }}
      setLoading();
      try {{
        const resp = await fetch("/fellowships/api/nearest?q=" + encodeURIComponent(address));
        const data = await resp.json();
        if (!resp.ok || !data.ok) {{
          const msg = (data && data.error) ? data.error : "Lookup failed.";
          setError(msg);
          return;
        }}
        setNearest(data);
      }} catch (err) {{
        setError("Network error while looking up address.");
      }}
    }}

    input.addEventListener("input", function() {{
      if (typingTimer) {{
        clearTimeout(typingTimer);
      }}
      const value = this.value;
      typingTimer = setTimeout(function() {{
        lookupNearest(value);
      }}, TYPING_DELAY);
    }});
  }})();
  </script>
</body>
</html>
"""
    return html


@house_fellowship_bp.route("/fellowships/attendance/export.csv")
@login_required
def export_house_fellowship_attendance_csv():
    """
    Download all house fellowship attendance entries as CSV.
    """
    return export_json_to_csv_response(
        "house_fellowships_data.json", "house_fellowships_attendance.csv"
    )