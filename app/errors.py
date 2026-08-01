"""One error type and one error shape for the whole app.

API responses always look like:

    {"error": {"code": "forbidden", "message": "You do not have access to this document."}}

Page requests get an HTML error page instead. The split happens in main.py's handler.
"""

from __future__ import annotations


class ApiError(Exception):
    """An error with a status code and a message that is safe to show a user."""

    def __init__(self, status_code: int, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = code or _DEFAULT_CODES.get(status_code, "error")

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}


_DEFAULT_CODES = {
    400: "bad_request",
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    500: "server_error",
}
