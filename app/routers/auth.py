"""Login, logout, and "who am I"."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import User
from app.schemas import LoginRequest
from app.security import (
    clear_session_cookie,
    get_current_user,
    set_session_cookie,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()

    # Same message either way: don't leak which emails exist.
    if user is None or not verify_password(payload.password, user.password_hash):
        raise ApiError(401, "Incorrect email or password.", code="invalid_credentials")

    set_session_cookie(response, user.id)
    return {"user": {"id": user.id, "name": user.name, "email": user.email}}


@router.post("/logout")
def logout(response: Response) -> dict:
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return {"user": {"id": user.id, "name": user.name, "email": user.email}}
