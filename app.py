"""Vercel entrypoint (zero-config FastAPI detection looks for app.py). The application lives in backend/main.py."""
from backend.main import app  # noqa: F401
