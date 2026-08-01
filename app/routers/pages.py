"""Server-rendered pages.

The dashboard and editor are rendered with data already fetched server-side, so the
first paint is never an empty skeleton. Interactive bits (autosave, sharing, import)
then talk to the JSON API.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.importers import SUPPORTED_LABEL
from app.models import User
from app.security import get_current_user_optional
from app.services import list_documents_for_user, load_document_for_read
from app.templating import templates

router = APIRouter(include_in_schema=False)

SEEDED_USERS = [
    {"email": "alice@ajaia.test", "name": "Alice Chen"},
    {"email": "bob@ajaia.test", "name": "Bob Patel"},
    {"email": "carol@ajaia.test", "name": "Carol Nwosu"},
]
SEED_PASSWORD = "password123"


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: Optional[User] = Depends(get_current_user_optional)):
    if user is not None:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "seeded_users": SEEDED_USERS,
            "seed_password": SEED_PASSWORD,
            "title": "Sign in",
        },
    )


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse("/login", status_code=303)

    documents = list_documents_for_user(db, user)
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "user": user,
            "owned": documents["owned"],
            "shared": documents["shared"],
            "supported_formats": SUPPORTED_LABEL,
            "max_upload_mb": round(get_settings().max_upload_bytes / (1024 * 1024)),
            "title": "My documents",
        },
    )


@router.get("/documents/{document_id}", response_class=HTMLResponse)
def editor_page(
    document_id: str,
    request: Request,
    user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(f"/login?next=/documents/{document_id}", status_code=303)

    # Raises ApiError 403/404, which main.py renders as an HTML error page.
    doc = load_document_for_read(db, user, document_id)

    return templates.TemplateResponse(
        request,
        "editor.html",
        {
            "user": user,
            "doc": doc,
            "is_owner": doc.owner_id == user.id,
            "content_json": doc.content or {"ops": [{"insert": "\n"}]},
            "supported_formats": SUPPORTED_LABEL,
            "max_upload_mb": round(get_settings().max_upload_bytes / (1024 * 1024)),
            "title": doc.title,
        },
    )


@router.get("/health", include_in_schema=True)
def health(db: Session = Depends(get_db)) -> dict:
    """Liveness probe for Railway; also confirms the DB connection is usable."""
    from sqlalchemy import text

    db.execute(text("SELECT 1"))
    return {"status": "ok"}
