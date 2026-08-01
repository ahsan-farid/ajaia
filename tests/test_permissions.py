"""The access-control matrix.

This is the most important test file in the project: sharing is the feature where a
bug is a data-leak rather than a cosmetic glitch. The rules are tested directly
against app.permissions with lightweight stand-ins, so the suite needs no database
and runs in milliseconds.
"""

from dataclasses import dataclass, field

import pytest

from app import permissions


@dataclass
class FakeUser:
    id: str


@dataclass
class FakeDoc:
    id: str
    owner_id: str


@dataclass
class FakeShare:
    shared_with_id: str


OWNER = FakeUser("user-owner")
COLLABORATOR = FakeUser("user-collab")
STRANGER = FakeUser("user-stranger")

DOC = FakeDoc(id="doc-1", owner_id=OWNER.id)
SHARES = [FakeShare(shared_with_id=COLLABORATOR.id)]


# (user, shares, can_read, can_write, can_delete, can_manage_shares)
MATRIX = [
    (OWNER, SHARES, True, True, True, True),
    (COLLABORATOR, SHARES, True, True, False, False),
    (STRANGER, SHARES, False, False, False, False),
    # With no shares at all, only the owner has any access.
    (OWNER, [], True, True, True, True),
    (COLLABORATOR, [], False, False, False, False),
]


@pytest.mark.parametrize("user,shares,read,write,delete,manage", MATRIX)
def test_permission_matrix(user, shares, read, write, delete, manage):
    assert permissions.can_read(user, DOC, shares) is read
    assert permissions.can_write(user, DOC, shares) is write
    assert permissions.can_delete(user, DOC, shares) is delete
    assert permissions.can_manage_shares(user, DOC, shares) is manage


def test_is_owner():
    assert permissions.is_owner(OWNER, DOC) is True
    assert permissions.is_owner(COLLABORATOR, DOC) is False


def test_sharing_grants_write_not_delete():
    """The central scope decision: shared access is read+write, never destructive."""
    assert permissions.can_write(COLLABORATOR, DOC, SHARES) is True
    assert permissions.can_delete(COLLABORATOR, DOC, SHARES) is False


def test_collaborator_cannot_reshare():
    """A collaborator must not be able to widen access to someone else's document."""
    assert permissions.can_manage_shares(COLLABORATOR, DOC, SHARES) is False


def test_none_shares_is_treated_as_empty():
    """Defensive: a document loaded without its shares must not grant access."""
    assert permissions.can_read(COLLABORATOR, DOC, None) is False
    assert permissions.can_read(OWNER, DOC, None) is True


def test_unrelated_share_does_not_grant_access():
    """A share row for a different user must not leak access to a third party."""
    shares = [FakeShare(shared_with_id="someone-else")]
    assert permissions.can_read(STRANGER, DOC, shares) is False


def test_share_for_other_document_is_not_consulted():
    """can_read only ever receives the shares of the document in question.

    Documented as a test so the contract stays obvious: callers must pass
    `document.shares`, not a global share list.
    """
    other_doc = FakeDoc(id="doc-2", owner_id="someone-else")
    assert permissions.can_read(COLLABORATOR, other_doc, []) is False
