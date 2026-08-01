"""Application settings, loaded from the environment (and a local .env file).

Railway's Postgres plugin exposes two URLs: DATABASE_URL points at an internal
hostname that only resolves inside Railway's network, while DATABASE_PUBLIC_URL
goes through their TCP proxy and works from anywhere. We prefer the public URL
when it is present so the same code can run on a laptop and on Railway without
branching.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path = PROJECT_ROOT / ".env") -> None:
    """Minimal .env loader.

    Values already present in the real environment always win, which is what we
    want on Railway where variables are injected by the platform.
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


class Settings:
    def __init__(self) -> None:
        _load_dotenv()

        raw_url = os.environ.get("DATABASE_PUBLIC_URL") or os.environ.get("DATABASE_URL") or ""
        self.database_url = self._normalise_db_url(raw_url)

        self.session_secret = os.environ.get("SESSION_SECRET", "")
        self.env = os.environ.get("ENV", "local").lower()
        self.max_upload_bytes = int(os.environ.get("MAX_UPLOAD_BYTES", 2 * 1024 * 1024))

        # Quill deltas are small, but a hostile client could POST megabytes of ops.
        self.max_content_bytes = int(os.environ.get("MAX_CONTENT_BYTES", 1024 * 1024))

        self._validate()

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @staticmethod
    def _normalise_db_url(url: str) -> str:
        """Force SQLAlchemy to use the psycopg 3 driver.

        Railway hands out `postgresql://...`, which SQLAlchemy maps to psycopg2 by
        default. We install psycopg 3, so the dialect has to be spelled out.
        """
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    def _validate(self) -> None:
        if not self.database_url:
            raise RuntimeError(
                "No database configured. Set DATABASE_PUBLIC_URL (local) or "
                "DATABASE_URL (Railway). See .env.example."
            )
        if not self.session_secret:
            raise RuntimeError(
                "SESSION_SECRET is not set. Generate one with:\n"
                '  python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        if self.is_production and len(self.session_secret) < 32:
            raise RuntimeError("SESSION_SECRET must be at least 32 characters in production.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
