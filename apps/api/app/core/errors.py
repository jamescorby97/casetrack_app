"""Errors that service code raises, and how they become HTTP responses.

Services raise these instead of FastAPI's HTTPException, so business logic
doesn't depend on the web layer. One handler turns them into JSON responses:
    {"detail": "<message>"}
The message is shown to the user, so it must never contain personal or
financial data.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class BadRequest(AppError):
    status_code = 400


class Unauthorized(AppError):
    """Not logged in, or the session has ended."""

    status_code = 401


class NotFound(AppError):
    status_code = 404


class Conflict(AppError):
    status_code = 409


class InvalidInput(AppError):
    status_code = 422


class TooManyRequests(AppError):
    status_code = 429


async def _handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


# Parts of a validation error that are safe to send back. FastAPI's default
# also includes "input" (what was submitted, e.g. a password or a client's
# details) and "ctx", so we drop those for every endpoint.
_SAFE_ERROR_KEYS = ("type", "loc", "msg")


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors: list[dict[str, Any]] = [
        {key: error[key] for key in _SAFE_ERROR_KEYS if key in error}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
