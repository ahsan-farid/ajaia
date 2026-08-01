"""File import endpoint.

Two modes, both hitting the same converter:

    mode=new     upload becomes a brand-new document owned by the uploader
    mode=insert  upload is converted and the Delta returned, for the editor to
                 insert at the cursor of an existing document

Validation order matters: we check extension, then size, then parse. Parsing is the
only expensive step, so it happens last and only on input we already trust the shape of.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.importers import (
    SUPPORTED_LABEL,
    UnsupportedFileError,
    import_to_delta,
    is_supported,
    title_from_filename,
)
from app.models import Document, User
from app.schemas import clean_title, validate_delta
from app.security import get_current_user
from app.services import serialise_document

router = APIRouter(prefix="/api/import", tags=["import"])


@router.post("")
async def import_file(
    file: UploadFile = File(...),
    mode: str = Form("new"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()

    if mode not in ("new", "insert"):
        raise ApiError(400, "Invalid import mode.")

    filename = (file.filename or "").strip()
    if not filename:
        raise ApiError(400, "No file was selected.")

    if not is_supported(filename):
        raise ApiError(
            415,
            f"Unsupported file type. Supported formats: {SUPPORTED_LABEL}.",
            code="unsupported_media_type",
        )

    data = await file.read()
    if not data:
        raise ApiError(400, "That file is empty.")

    if len(data) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes / (1024 * 1024)
        raise ApiError(
            413,
            f"That file is too large. The limit is {limit_mb:.0f} MB.",
            code="payload_too_large",
        )

    try:
        delta = import_to_delta(filename, data)
    except UnsupportedFileError as exc:
        raise ApiError(415, str(exc), code="unsupported_media_type") from exc
    except ValueError as exc:
        raise ApiError(400, str(exc), code="unreadable_file") from exc

    # Run imported content through the same validator as browser-submitted content:
    # one gate into the database, no exceptions.
    delta = validate_delta(delta)

    if mode == "insert":
        return {"mode": "insert", "content": delta, "filename": filename}

    doc = Document(
        owner_id=user.id,
        title=clean_title(title_from_filename(filename)),
        content=delta,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return {"mode": "new", "document": serialise_document(doc, user.id)}
