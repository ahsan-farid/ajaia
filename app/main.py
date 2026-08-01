"""FastAPI application: JSON API + server-rendered pages in one service.

Error handling policy: every failure produces a uniform JSON envelope for /api/*
routes and an HTML error page for everything else. Unexpected exceptions are logged
server-side and reported to the user as a generic message - stack traces never reach
the browser.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import PROJECT_ROOT, get_settings
from app.db import init_db
from app.errors import ApiError
from app.routers import auth, documents, imports, pages, shares
from app.templating import templates

logger = logging.getLogger("ajaia")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables on boot. Safe to run repeatedly; keeps Railway deploys to a
    # single step with no separate migration job.
    init_db()
    logger.info("Database ready (env=%s)", get_settings().env)
    yield


app = FastAPI(
    title="Ajaia Docs",
    description="A lightweight collaborative document editor.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(PROJECT_ROOT / "app" / "static")), name="static")

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(shares.router)
app.include_router(imports.router)
app.include_router(pages.router)


@app.middleware("http")
async def no_store_api_responses(request: Request, call_next):
    """Stop browsers caching API reads.

    Belt and braces with the client's `cache: 'no-store'`: a cached GET served after a
    mutation shows the user stale data (e.g. a collaborator list that omits the person
    just added). Pages are excluded so static assets keep their normal caching.
    """
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, must-revalidate"
    return response


def _wants_json(request: Request) -> bool:
    return request.url.path.startswith("/api/") or "application/json" in request.headers.get(
        "accept", ""
    )


def _error_page(request: Request, status_code: int, message: str):
    return templates.TemplateResponse(
        request,
        "error.html",
        {"status_code": status_code, "message": message, "title": f"Error {status_code}"},
        status_code=status_code,
    )


@app.exception_handler(ApiError)
async def handle_api_error(request: Request, exc: ApiError):
    if _wants_json(request):
        return JSONResponse(exc.to_dict(), status_code=exc.status_code)
    # An unauthenticated page request should land on the sign-in page, not an error.
    if exc.status_code == 401:
        from fastapi.responses import RedirectResponse

        return RedirectResponse("/login", status_code=303)
    return _error_page(request, exc.status_code, exc.message)


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: StarletteHTTPException):
    message = exc.detail if isinstance(exc.detail, str) else "Something went wrong."
    if exc.status_code == 404:
        message = "We couldn't find that page."
    if _wants_json(request):
        return JSONResponse(
            {"error": {"code": "http_error", "message": message}}, status_code=exc.status_code
        )
    return _error_page(request, exc.status_code, message)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    """Turn Pydantic's nested error list into one readable sentence."""
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", ()) if p not in ("body", "query"))
    detail = first.get("msg", "Invalid input.")
    message = f"{field}: {detail}" if field else detail

    if _wants_json(request):
        return JSONResponse(
            {"error": {"code": "validation_error", "message": message}}, status_code=422
        )
    return _error_page(request, 422, message)


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    message = "Something went wrong on our end. Please try again."
    if _wants_json(request):
        return JSONResponse({"error": {"code": "server_error", "message": message}}, status_code=500)
    return _error_page(request, 500, message)
