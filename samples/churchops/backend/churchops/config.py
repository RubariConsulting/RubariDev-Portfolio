from pathlib import Path
import os

# Base directory of backend/
BASE_DIR = Path(__file__).resolve().parents[1]

# Instance directory (Flask standard)
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)

# Database
DB_PATH = INSTANCE_DIR / "churchops.db"

# App environment
ENV = os.getenv("CHURCHOPS_ENV", "development")

# Security
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")

# Demo settings
DEMO_USERNAME = "demo"
DEMO_ROLE = "viewer"