"""Request/response schemas and Quill Delta validation.

The important piece here is `validate_delta`. Document content arrives from the
browser as JSON and is written straight into Postgres, so it is untrusted input. We
validate it against an allowlist of ops and formatting attributes rather than
accepting arbitrary JSON:

* every op must be `{"insert": <str|embed>, "attributes"?: {...}}`
* attribute names must be ones our toolbar can actually produce
* attribute values are type-checked (no nested objects smuggled through)
* total size is capped

That means a hostile client cannot persist a payload that would render as something
unexpected for the next reader of a shared document. We store structured Delta rather
than HTML precisely so this check is possible.
"""

from __future__ import annotations

import json
import re
from typing import Annotated, Any, Optional

from pydantic import AfterValidator, BaseModel, Field, field_validator

from app.config import get_settings
from app.errors import ApiError

MAX_TITLE_LENGTH = 200

# Pragmatic email validation instead of pydantic's EmailStr.
#
# EmailStr (via the email-validator package) rejects reserved TLDs, including
# `.test` - but `.test` is precisely the domain RFC 2606 reserves for
# documentation and demo accounts, which is what our seeded users use. Rather than
# rename the demo accounts to satisfy the library, we validate shape ourselves:
# non-empty local part, a single @, a dotted domain, no whitespace. That is the
# right level of strictness for an app that only ever matches an email against
# rows already in our own users table.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")


def _validate_email(value: str) -> str:
    normalised = value.strip().lower()
    if not _EMAIL_RE.match(normalised):
        raise ValueError("must be a valid email address")
    if len(normalised) > 255:
        raise ValueError("email address is too long")
    return normalised


Email = Annotated[str, Field(max_length=255), AfterValidator(_validate_email)]

# Formats our toolbar can produce. Anything else is rejected.
_ALLOWED_ATTRIBUTES: dict[str, type | tuple] = {
    "bold": bool,
    "italic": bool,
    "underline": bool,
    "header": (int, type(None)),
    "list": str,          # "bullet" | "ordered"
    "indent": int,
}
_ALLOWED_LIST_VALUES = {"bullet", "ordered"}
_ALLOWED_HEADER_VALUES = {1, 2, 3}
_MAX_INDENT = 8


def validate_delta(value: Any) -> dict:
    """Validate and normalise a Quill Delta. Raises ApiError(422) on bad input."""
    if not isinstance(value, dict):
        raise ApiError(422, "Document content must be an object with an 'ops' array.")

    ops = value.get("ops")
    if not isinstance(ops, list):
        raise ApiError(422, "Document content must contain an 'ops' array.")

    if len(ops) > 20_000:
        raise ApiError(413, "Document is too large. Please split it into smaller documents.")

    size = len(json.dumps(value).encode("utf-8"))
    if size > get_settings().max_content_bytes:
        raise ApiError(413, "Document is too large to save. Please shorten it.")

    clean_ops = [_validate_op(op, index) for index, op in enumerate(ops)]
    return {"ops": clean_ops}


def _validate_op(op: Any, index: int) -> dict:
    if not isinstance(op, dict):
        raise ApiError(422, f"Operation {index} is not an object.")

    if "insert" not in op:
        # Deltas stored as a document (rather than a change) only ever use inserts.
        raise ApiError(422, f"Operation {index} must be an insert.")

    insert = op["insert"]
    if not isinstance(insert, str):
        # Embeds (images, video) are out of scope; reject rather than store blindly.
        raise ApiError(
            422, "Only text content is supported. Images and embeds are not available yet."
        )

    clean: dict[str, Any] = {"insert": insert}

    attributes = op.get("attributes")
    if attributes is not None:
        if not isinstance(attributes, dict):
            raise ApiError(422, f"Operation {index} has invalid attributes.")
        clean_attrs = {}
        for key, val in attributes.items():
            if key not in _ALLOWED_ATTRIBUTES:
                raise ApiError(422, f"Unsupported formatting attribute: {key!r}.")
            clean_attrs[key] = _validate_attribute(key, val)
        if clean_attrs:
            clean["attributes"] = clean_attrs

    return clean


def _validate_attribute(key: str, val: Any) -> Any:
    expected = _ALLOWED_ATTRIBUTES[key]
    if not isinstance(val, expected):
        raise ApiError(422, f"Attribute {key!r} has an invalid value.")
    if key == "list" and val not in _ALLOWED_LIST_VALUES:
        raise ApiError(422, f"Unsupported list type: {val!r}.")
    if key == "header" and val is not None and val not in _ALLOWED_HEADER_VALUES:
        raise ApiError(422, "Only heading levels 1-3 are supported.")
    if key == "indent" and not (0 <= val <= _MAX_INDENT):
        raise ApiError(422, "Indent level is out of range.")
    if key == "bold" or key == "italic" or key == "underline":
        if val is not True:
            raise ApiError(422, f"Attribute {key!r} must be true when present.")
    return val


def empty_delta() -> dict:
    return {"ops": [{"insert": "\n"}]}


def clean_title(raw: Optional[str], fallback: str = "Untitled document") -> str:
    """Collapse whitespace, enforce length, never allow an empty title."""
    title = " ".join((raw or "").split())
    if not title:
        return fallback
    return title[:MAX_TITLE_LENGTH]


# --------------------------------------------------------------------------- payloads


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=200)


class DocumentCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=MAX_TITLE_LENGTH)
    content: Optional[dict] = None


class DocumentUpdate(BaseModel):
    """Both fields optional so the editor can PATCH a title or content independently."""

    title: Optional[str] = Field(default=None, max_length=MAX_TITLE_LENGTH)
    content: Optional[dict] = None

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("Title cannot be empty.")
        return v


class ShareCreate(BaseModel):
    email: Email
