# backend/churchops/routes/locator.py

import os
import json
from pathlib import Path

from flask import Blueprint
from dotenv import load_dotenv

from churchops.layout import build_nav

locator_bp = Blueprint("locator", __name__)

# Load .env so we can read MAPBOX_ACCESS_TOKEN
load_dotenv()
MAPBOX_TOKEN = os.getenv("MAPBOX_ACCESS_TOKEN", "")

# For now we keep house fellowships hard-coded here.
# Later you can move them into a JSON file if you like.
HOUSE_FELLOWSHIPS = [
    {
        "name": "HF - East Side",
        "address": "123 Real Street, Saint John, NB",
        "lat": 45.27,
        "lng": -66.03,
    },
    {
        "name": "HF - North End",
        "address": "456 Real Ave, Saint John, NB",
        "lat": 45.30,
        "lng": -66.06,
    },
]


@locator_bp.route("/fellowships/locator")
def locator_page() -> str:
    """
    House fellowship locator page.
    - Left: address input + nearest fellowship text
    - Right: Mapbox map + all fellowships list
    """

    nav_html = build_nav(active="fellowships")

    token_json = json.dumps(MAPBOX_TOKEN)
    fellows_json = json.dumps(HOUSE_FELLOWSHIPS)

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>House Fellowship Locator – ChurchOps</title>

  <link rel="stylesheet" href="/static/style.css" />

  <!-- Mapbox GL CSS & JS -->
  <link
    href="https://api.mapbox.com/mapbox-gl-js/v2.15.0/mapbox-gl.css"
    rel="stylesheet"
  />
  <script src="https://api.mapbox.com/mapbox-gl-js/v2.15.0/mapbox-gl.js"></script>
</head>
<body class="page-hf-locator">
{nav_html}

<div class="page-container page-hf-locator">
  <div class="container">
    <h1>House Fellowship Locator</h1>
    <p class="subtitle">
      Enter your address and we will show you the nearest house fellowship location.
    </p>

    <div class="locator-columns">
      <!-- LEFT: address + nearest text -->
      <div class="locator-panel">
        <div class="form-row">
          <label for="hf-address-input">Your address</label>
          <input
            id="hf-address-input"
            type="text"
            class="input"
            placeholder="Start typing your address..."
          />
        </div>

        <p class="page-footnote" id="hf-helper-text">
          Start typing your address. As you pause, we'll look it up and show the
          closest house fellowship below.
        </p>

        <div class="page-card" style="margin-top: 8px; padding: 14px 16px;">
          <h3 style="margin-top: 0; font-size: 13px;">Nearest house fellowship</h3>
          <p id="hf-nearest-text" style="font-size: 13px; color: #4b5563;">
            No address searched yet. Begin typing above to find the closest fellowship.
          </p>
        </div>
      </div>

      <!-- RIGHT: map + all fellowships list -->
      <div class="locator-panel">
        <h3 style="margin-top: 0; font-size: 13px;">All House Fellowships</h3>
        <p class="page-footnote">
          These are the locations configured for this parish.
        </p>

        <ul id="hf-all-list" style="margin-top: 4px; font-size: 13px;">
          <!-- Filled by JS -->
        </ul>

        <div id="hf-map" class="locator-map"></div>
      </div>
    </div>

    <p class="page-footnote">
      This tool uses Mapbox for address lookup. Distances are approximate and for guidance only.
    </p>
  </div>
</div>

<script>
  const MAPBOX_TOKEN = {token_json};
  const FELLOWSHIPS = {fellows_json};

  function distKm(aLat, aLng, bLat, bLng) {{
    const R = 6371;
    const toRad = (x) => x * Math.PI / 180;
    const dLat = toRad(bLat - aLat);
    const dLng = toRad(bLng - aLng);
    const sa =
      Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(toRad(aLat)) *
        Math.cos(toRad(bLat)) *
        Math.sin(dLng / 2) *
        Math.sin(dLng / 2);
    const c = 2 * Math.atan2(Math.sqrt(sa), Math.sqrt(1 - sa));
    return R * c;
  }}

  async function findNearest(map) {{
    const input = document.getElementById("hf-address-input");
    const nearestText = document.getElementById("hf-nearest-text");

    const query = (input.value || "").trim();
    if (!query) {{
      nearestText.textContent = "Please type an address first.";
      return;
    }}

    try {{
      const url =
        "https://api.mapbox.com/geocoding/v5/mapbox.places/" +
        encodeURIComponent(query) +
        ".json?access_token=" +
        MAPBOX_TOKEN +
        "&limit=1";

      const resp = await fetch(url);
      const data = await resp.json();

      if (!data.features || !data.features.length) {{
        nearestText.textContent = "Address not found. Try a more specific address.";
        return;
      }}

      const feature = data.features[0];
      const lng = feature.center[0];
      const lat = feature.center[1];

      let best = null;
      let bestDist = Infinity;

      FELLOWSHIPS.forEach((f) => {{
        const d = distKm(lat, lng, f.lat, f.lng);
        if (d < bestDist) {{
          bestDist = d;
          best = f;
        }}
      }});

      if (!best) {{
        nearestText.textContent = "No house fellowships configured yet.";
        return;
      }}

      nearestText.textContent =
        "Nearest house fellowship to:\\n" +
        feature.place_name +
        "\\n" +
        best.name + ", " + best.address +
        "\\nApprox. distance ≈ " +
        bestDist.toFixed(2) + " km";

      // Fly map to nearest fellowship
      if (map) {{
        map.flyTo({{ center: [best.lng, best.lat], zoom: 12 }});
      }}
    }} catch (err) {{
      console.error("Error looking up address", err);
      nearestText.textContent =
        "There was a problem looking up that address. Please try again.";
    }}
  }}

  function initLocator() {{
    console.log("Locator init – MAPBOX token length:", MAPBOX_TOKEN ? MAPBOX_TOKEN.length : 0);

    if (!MAPBOX_TOKEN) {{
      console.warn("MAPBOX_ACCESS_TOKEN is not configured or is empty.");
    }}

    mapboxgl.accessToken = MAPBOX_TOKEN || "";

    const defaultCenter = FELLOWSHIPS.length
      ? [FELLOWSHIPS[0].lng, FELLOWSHIPS[0].lat]
      : [-66.06, 45.27];

    const map = new mapboxgl.Map({{
      container: "hf-map",
      style: "mapbox://styles/mapbox/streets-v11",
      center: defaultCenter,
      zoom: 11,
    }});

    // Render list + markers
    const listEl = document.getElementById("hf-all-list");
    listEl.innerHTML = "";
    FELLOWSHIPS.forEach((f) => {{
      const li = document.createElement("li");
      li.textContent = f.name + " – " + f.address;
      listEl.appendChild(li);

      new mapboxgl.Marker()
        .setLngLat([f.lng, f.lat])
        .setPopup(new mapboxgl.Popup().setText(f.name + "\\n" + f.address))
        .addTo(map);
    }});

    // Wire up search
    const input = document.getElementById("hf-address-input");
    input.addEventListener("keydown", (e) => {{
      if (e.key === "Enter") {{
        e.preventDefault();
        findNearest(map);
      }}
    }});
    input.addEventListener("blur", () => findNearest(map));
  }}

  document.addEventListener("DOMContentLoaded", initLocator);
</script>
</body>
</html>
"""
    return html