"""Shared document lookups.

`load_document_for_read` / `load_document_for_write` are the choke points every
document route uses. They combine "does it exist" (404) with "may this user touch it"
(403) so no handler can accidentally skip one of the two checks.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import permissions
from app.errors import ApiError
from app.models import Document, Share, User


def get_document(db: Session, document_id: str) -> Document:
    doc = db.execute(
        select(Document)
        .where(Document.id == document_id)
        .options(selectinload(Document.shares), selectinload(Document.owner))
    ).scalar_one_or_none()

    if doc is None:
        raise ApiError(404, "That document does not exist or has been deleted.")
    return doc


def _authorise(user: User, doc: Document, action: str) -> Document:
    checker = {
        "read": permissions.can_read,
        "write": permissions.can_write,
        "delete": permissions.can_delete,
        "share": permissions.can_manage_shares,
    }[action]

    if not checker(user, doc, doc.shares):
        if action == "delete":
            raise ApiError(403, "Only the document owner can delete it.")
        if action == "share":
            raise ApiError(403, "Only the document owner can manage sharing.")
        raise ApiError(403, "You do not have access to this document.")
    return doc


def load_document_for_read(db: Session, user: User, document_id: str) -> Document:
    return _authorise(user, get_document(db, document_id), "read")


def load_document_for_write(db: Session, user: User, document_id: str) -> Document:
    return _authorise(user, get_document(db, document_id), "write")


def load_document_for_delete(db: Session, user: User, document_id: str) -> Document:
    return _authorise(user, get_document(db, document_id), "delete")


def load_document_for_sharing(db: Session, user: User, document_id: str) -> Document:
    return _authorise(user, get_document(db, document_id), "share")


def serialise_document(doc: Document, current_user_id: str, *, include_content: bool = False) -> dict:
    data = {
        "id": doc.id,
        "title": doc.title,
        "owner": {"id": doc.owner.id, "name": doc.owner.name, "email": doc.owner.email},
        "is_owner": doc.owner_id == current_user_id,
        "shared_count": len(doc.shares),
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
    }
    if include_content:
        data["content"] = doc.content or {"ops": [{"insert": "\n"}]}
    return data


def list_documents_for_user(db: Session, user: User) -> dict:
    """Documents the user owns, and documents shared with them - kept separate.

    The dashboard renders these as two sections, so the split belongs in the query
    layer rather than being derived in the template.
    """
    owned = (
        db.execute(
            select(Document)
            .where(Document.owner_id == user.id)
            .options(selectinload(Document.shares), selectinload(Document.owner))
            .order_by(Document.updated_at.desc())
        )
        .scalars()
        .all()
    )

    shared = (
        db.execute(
            select(Document)
            .join(Share, Share.document_id == Document.id)
            .where(Share.shared_with_id == user.id)
            .options(selectinload(Document.shares), selectinload(Document.owner))
            .order_by(Document.updated_at.desc())
        )
        .scalars()
        .all()
    )

    return {
        "owned": [serialise_document(d, user.id) for d in owned],
        "shared": [serialise_document(d, user.id) for d in shared],
    }
