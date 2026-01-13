# backend/app.py

from __future__ import annotations

import os

from churchops import create_app  # uses db.init_app(app) inside
from churchops.models import db           # the SQLAlchemy() instance
from churchops.config import INSTANCE_DIR, SECRET_KEY, DB_PATH

# -------------------------------------------------------------------
# Create the Flask application via the factory
# -------------------------------------------------------------------
# Make sure instance folder exists (Flask/SQLite convention)
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

app = create_app()

# Force config alignment (single source of truth)
app.config["SECRET_KEY"] = SECRET_KEY

# Ensure the app is using the instance DB (only set if not already configured)
app.config.setdefault("SQLALCHEMY_DATABASE_URI", f"sqlite:///{DB_PATH}")
app.config.setdefault("SQLALCHEMY_TRACK_MODIFICATIONS", False)

# Optional: create tables on startup (keeps your current behaviour)
with app.app_context():
    db.create_all()


# -------------------------------------------------------------------
# Entry point (dev only). In prod, gunicorn runs `app:app`
# -------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
