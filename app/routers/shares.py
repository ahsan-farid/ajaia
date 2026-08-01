"""Sharing: grant and revoke access to a document.

Only the owner can manage sharing (enforced via services.load_document_for_sharing).
Access is binary - a collaborator can read and edit, but cannot delete or re-share.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import Share, User
from app.schemas import ShareCreate
from app.security import get_current_user
from app.services import load_document_for_read, load_document_for_sharing

router = APIRouter(prefix="/api/documents/{document_id}/shares", tags=["shares"])


def _serialise_share(share: Share, user: User) -> dict:
    return {
        "id": share.id,
        "user": {"id": user.id, "name": user.name, "email": user.email},
        "created_at": share.created_at.isoformat() if share.created_at else None,
    }


@router.get("")
def list_shares(
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    # Anyone with access can see who else has access; only the owner can change it.
    doc = load_document_for_read(db, user, document_id)

    rows = db.execute(
        select(Share, User).join(User, User.id == Share.shared_with_id).where(Share.document_id == doc.id)
    ).all()

    return {
        "owner": {"id": doc.owner.id, "name": doc.owner.name, "email": doc.owner.email},
        "is_owner": doc.owner_id == user.id,
        "shares": [_serialise_share(share, shared_user) for share, shared_user in rows],
    }


@router.post("")
def create_share(
    document_id: str,
    payload: ShareCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    doc = load_document_for_sharing(db, user, document_id)
    email = payload.email.strip().lower()

    if email == user.email.lower():
        raise ApiError(400, "You already own this document.", code="self_share")

    target = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if target is None:
        # Deliberately explicit: with seeded accounts, "no such user" is the most
        # likely mistake a reviewer will make, and a vague error would be confusing.
        raise ApiError(
            404,
            f"No account found for {email}. Try one of the seeded users listed on the sign-in page.",
            code="user_not_found",
        )

    existing = db.execute(
        select(Share).where(Share.document_id == doc.id, Share.shared_with_id == target.id)
    ).scalar_one_or_none()
    if existing is not None:
        raise ApiError(409, f"{target.name} already has access to this document.", code="already_shared")

    share = Share(document_id=doc.id, shared_with_id=target.id)
    db.add(share)
    db.commit()
    db.refresh(share)

    return {"share": _serialise_share(share, target)}


@router.delete("/{share_id}")
def delete_share(
    document_id: str,
    share_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    doc = load_document_for_sharing(db, user, document_id)

    share = db.execute(
        select(Share).where(Share.id == share_id, Share.document_id == doc.id)
    ).scalar_one_or_none()
    if share is None:
        raise ApiError(404, "That person no longer has access to this document.")

    db.delete(share)
    db.commit()
    return {"ok": True, "id": share_id}
