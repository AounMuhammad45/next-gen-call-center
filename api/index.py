import os
import sys
from pathlib import Path

# Ensure backend/ is on Python path for Vercel serverless runtime
ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Serverless-safe defaults when running on Vercel without external DB/storage env vars
if os.environ.get("VERCEL"):
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/nextgen_dialer.db")
    os.environ.setdefault("RECORDINGS_DIR", "/tmp/nextgen_recordings")
    os.environ.setdefault("APP_ENV", "production")

from app.main import app  # noqa: E402, F401
