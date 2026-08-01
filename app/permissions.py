"""Access control for documents.

Every route that touches a document goes through this module. Keeping the rules in
one place (rather than inlining `doc.owner_id == user.id` checks in each handler) is
what makes the sharing model auditable: there is exactly one definition of who can
read, write, and delete.

The model is intentionally simple:

    owner                -> read, write, delete, manage sharing
    shared-with user     -> read, write
    everyone else        -> nothing

Functions take plain objects with `id` / `owner_id` attributes rather than requiring
ORM instances, so the rules are unit-testable without a database.
"""

from __future__ import annotations

from typing import Iterable, Protocol


class HasId(Protocol):
    id: str


class DocumentLike(Protocol):
    id: str
    owner_id: str


def is_owner(user: HasId, document: DocumentLike) -> bool:
    return user.id == document.owner_id


def _shared_with_ids(shares: Iterable) -> set[str]:
    return {s.shared_with_id for s in shares or []}


def can_read(user: HasId, document: DocumentLike, shares: Iterable) -> bool:
    """Owner or any user the document has been shared with."""
    return is_owner(user, document) or user.id in _shared_with_ids(shares)


def can_write(user: HasId, document: DocumentLike, shares: Iterable) -> bool:
    """Same as read: sharing grants edit access in this scope."""
    return can_read(user, document, shares)


def can_delete(user: HasId, document: DocumentLike, shares: Iterable = ()) -> bool:
    """Owner only. A collaborator losing someone else's document would be surprising."""
    return is_owner(user, document)


def can_manage_shares(user: HasId, document: DocumentLike, shares: Iterable = ()) -> bool:
    """Owner only. Collaborators cannot re-share a document onward."""
    return is_owner(user, document)
