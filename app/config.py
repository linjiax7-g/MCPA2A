from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"


def load_environment() -> None:
    """Load environment variables from .env if python-dotenv is available."""
    if load_dotenv and ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH)


def get_env(key: str, default: Optional[str] = None) -> Optional[str]:
    """Return an environment variable, loading .env if needed."""
    load_environment()
    return os.getenv(key, default)


def require_env(key: str) -> str:
    """Return an environment variable or raise an error if missing."""
    value = get_env(key)
    if not value:
        raise RuntimeError(f"{key} is required but not set.")
    return value


def get_db_path() -> Path:
    """Resolve the SQLite database path."""
    raw = get_env("CUSTOMER_SERVICE_DB")
    if raw:
        return Path(raw).expanduser().resolve()
    return (BASE_DIR / "customer_service.db").resolve()


