"""Jinja2 environment shared by the page routes and the error handlers."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi.templating import Jinja2Templates

from app.config import PROJECT_ROOT

templates = Jinja2Templates(directory=str(PROJECT_ROOT / "app" / "templates"))


def to_json(value) -> str:
    """Embed data in a <script> tag safely.

    Escaping `<` and the JSON-LD separators prevents a document whose text contains
    `</script>` from breaking out of the tag.
    """
    return (
        json.dumps(value)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def relative_time(value) -> str:
    """'3 minutes ago' style formatting for document lists."""
    if not isinstance(value, str):
        return ""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)

    seconds = (datetime.now(timezone.utc) - moment).total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        minutes = int(seconds // 60)
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    if seconds < 86400:
        hours = int(seconds // 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = int(seconds // 86400)
    if days < 30:
        return f"{days} day{'s' if days != 1 else ''} ago"
    return moment.strftime("%d %b %Y")


templates.env.filters["tojson_safe"] = to_json
templates.env.filters["relative_time"] = relative_time
