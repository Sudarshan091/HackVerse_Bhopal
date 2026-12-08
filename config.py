import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
MAX_IMAGE_BYTES = 5 * 1024 * 1024
VERCEL_MAX_IMAGE_BYTES = 4_400_000


def image_limit_label(limit):
    return "5 MB" if limit == MAX_IMAGE_BYTES else f"{limit / 1_000_000:g} MB"


def settings():
    load_dotenv(ROOT / ".env")
    on_vercel = os.getenv("VERCEL") == "1"
    image_limit = VERCEL_MAX_IMAGE_BYTES if on_vercel else MAX_IMAGE_BYTES
    return {
        "ON_VERCEL": on_vercel,
        "TURSO_DATABASE_URL": os.getenv("TURSO_DATABASE_URL", ""),
        "TURSO_AUTH_TOKEN": os.getenv("TURSO_AUTH_TOKEN", ""),
        "SECRET_KEY": os.getenv("SECRET_KEY") or None,
        "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY", ""),
        "GEMINI_MODEL": os.getenv("GEMINI_MODEL", ""),
        "GEMINI_TIMEOUT_MS": 35_000,
        "LIVE_SCAN_LIMITS": ((60, 5, 12), (86_400, 20, 120)) if on_vercel else (),
        "SESSION_COOKIE_SECURE": on_vercel or os.getenv("SESSION_COOKIE_SECURE") == "1",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "MAX_IMAGE_BYTES": image_limit,
        "MAX_IMAGE_LABEL": image_limit_label(image_limit),
        "MAX_CONTENT_LENGTH": image_limit + 64 * 1024,
        "MAX_FORM_MEMORY_SIZE": 256 * 1024,
        "MAX_FORM_PARTS": 4,
    }
