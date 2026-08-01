"""Document CRUD."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Document, User
from app.schemas import (
    DocumentCreate,
    DocumentUpdate,
    clean_title,
    empty_delta,
    validate_delta,
)
from app.security import get_current_user
from app.services import (
    list_documents_for_user,
    load_document_for_delete,
    load_document_for_read,
    load_document_for_write,
    serialise_document,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("")
def list_documents(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    return list_documents_for_user(db, user)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_document(
    payload: DocumentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    content = validate_delta(payload.content) if payload.content is not None else empty_delta()

    doc = Document(
        owner_id=user.id,
        title=clean_title(payload.title),
        content=content,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return serialise_document(doc, user.id, include_content=True)


@router.get("/{document_id}")
def get_document_detail(
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    doc = load_document_for_read(db, user, document_id)
    return serialise_document(doc, user.id, include_content=True)


@router.patch("/{document_id}")
def update_document(
    document_id: str,
    payload: DocumentUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    doc = load_document_for_write(db, user, document_id)

    if payload.title is not None:
        doc.title = clean_title(payload.title, fallback=doc.title)

    if payload.content is not None:
        doc.content = validate_delta(payload.content)

    db.commit()
    db.refresh(doc)
    return serialise_document(doc, user.id)


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    doc = load_document_for_delete(db, user, document_id)
    db.delete(doc)  # shares cascade
    db.commit()
    return {"ok": True, "id": document_id}
