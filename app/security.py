"""Password hashing and cookie-based sessions.

No auth framework here on purpose: with three seeded accounts, `next-auth`-style
machinery would be more surface than substance. What we do keep is the parts that
actually matter for correctness:

* passwords are hashed with scrypt (stdlib, memory-hard) and never stored in plain text
* password comparison is constant-time
* the session cookie is signed (itsdangerous), httpOnly, SameSite=Lax, and Secure in prod
* a tampered or expired cookie is treated as "not logged in", never a 500
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from typing import Optional

from fastapi import Depends, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import User

SESSION_COOKIE = "ajaia_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SALT_BYTES = 16


# --------------------------------------------------------------------------- passwords


def hash_password(password: str) -> str:
    """Return `scrypt$<salt_hex>$<hash_hex>`."""
    salt = os.urandom(_SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification. Malformed hashes fail closed."""
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, AttributeError):
        return False

    candidate = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P
    )
    return hmac.compare_digest(candidate, expected)


# --------------------------------------------------------------------------- sessions


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().session_secret, salt="ajaia-session")


def create_session_token(user_id: str) -> str:
    return _serializer().dumps({"uid": user_id})


def read_session_token(token: str) -> Optional[str]:
    """Return the user id, or None if the cookie is missing, forged, or stale."""
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired, Exception):  # noqa: BLE001 - fail closed
        return None
    if not isinstance(data, dict):
        return None
    uid = data.get("uid")
    return uid if isinstance(uid, str) else None


def set_session_cookie(response, user_id: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        create_session_token(user_id),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=get_settings().is_production,
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def new_secret() -> str:
    return secrets.token_urlsafe(48)


# --------------------------------------------------------------------------- dependencies


def get_current_user_optional(
    request: Request, db: Session = Depends(get_db)
) -> Optional[User]:
    uid = read_session_token(request.cookies.get(SESSION_COOKIE, ""))
    if not uid:
        return None
    return db.get(User, uid)


def get_current_user(
    user: Optional[User] = Depends(get_current_user_optional),
) -> User:
    """Require a logged-in user; raise 401 otherwise."""
    if user is None:
        raise ApiError(401, "Not authenticated. Please sign in.", code="unauthenticated")
    return user
