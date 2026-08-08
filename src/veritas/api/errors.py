"""Turning a Veritas failure into an HTTP one.

The exception hierarchy already draws the line that matters:
:class:`~veritas.shared.errors.VeritasError` is an expected domain failure and
anything else is a defect. This module keeps that distinction on the wire, and
the reason is the same one ``docs/adr/0007-cli-report-surface.md`` §4 gives for
the exit codes - *"the documentation is wrong"* and *"the tool could not run"*
have different owners and different fixes, and a client that cannot tell them
apart will treat both as noise.

So a 4xx means the request was wrong, a 503 means this deployment cannot serve
it and the body says which setting decides that, and a 500 means Veritas has a
bug. Nothing is a bare 500 with a stack trace, and no response body ever carries
one: an error's ``context`` mapping is structured, small, and documented as never
holding a secret.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final, cast

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from veritas.api.schemas.common import ErrorBody, ErrorOut
from veritas.shared.errors import (
    ConfigurationError,
    DomainValidationError,
    SourceUnavailableError,
    StorageError,
    VeritasError,
)
from veritas.shared.logging import get_logger

__all__ = [
    "ERROR_RESPONSES",
    "ApiError",
    "CapabilityUnavailableError",
    "NotFoundError",
    "error_response",
    "install_error_handlers",
]

_LOG = get_logger(__name__)


class ApiError(Exception):
    """A failure the router itself decided on, with the status it means."""

    def __init__(self, status_code: int, code: str, message: str, /, **context: object) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.context = dict(context)


class NotFoundError(ApiError):
    """Nothing is stored under the identifier the request used."""

    def __init__(self, message: str, /, **context: object) -> None:
        super().__init__(status.HTTP_404_NOT_FOUND, "not_found", message, **context)


class CapabilityUnavailableError(ApiError):
    """This deployment cannot do what was asked, and the body says why.

    503 rather than 501: the capability is implemented, this deployment is not
    configured for it, and the difference is a setting away. The detail comes
    from :mod:`veritas.api.capabilities`, so the answer names the variable.
    """

    def __init__(self, capability: str, detail: str, /) -> None:
        super().__init__(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "capability_unavailable",
            detail,
            capability=capability,
        )


#: Which Veritas failure means what over HTTP. Ordered most specific first;
#: ``VeritasError`` itself is the fallback and is deliberately a 500, because an
#: error nobody classified is an error nobody has thought about.
_STATUS: Final[tuple[tuple[type[VeritasError], int, str], ...]] = (
    (DomainValidationError, status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_request"),
    (ConfigurationError, status.HTTP_503_SERVICE_UNAVAILABLE, "capability_unavailable"),
    (StorageError, status.HTTP_503_SERVICE_UNAVAILABLE, "storage_unavailable"),
    (SourceUnavailableError, status.HTTP_404_NOT_FOUND, "source_unavailable"),
)


#: Context keys that never cross the HTTP boundary. A ``VeritasError`` carries
#: structured context for the *log*, where an absolute path is exactly what an
#: operator needs; the same field in a response tells an unauthenticated caller
#: where repositories live on disk and how the host is laid out. The log keeps
#: everything, the response keeps what a client can act on.
WITHHELD_CONTEXT_KEYS: Final[frozenset[str]] = frozenset({"root", "path", "target", "database"})


def public_context(context: Mapping[str, object]) -> dict[str, object]:
    """Return ``context`` with server-side location details removed."""
    return {key: value for key, value in context.items() if key not in WITHHELD_CONTEXT_KEYS}


def error_response(
    status_code: int, code: str, message: str, context: Mapping[str, object] | None = None
) -> JSONResponse:
    """Return the one body shape every failure uses."""
    safe = public_context(context) if context else {}
    body = ErrorOut(error=ErrorBody(code=code, message=message, context=safe))
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


def install_error_handlers(app: FastAPI) -> None:
    """Register the handlers that keep every failure in one shape."""

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, raised: Exception) -> JSONResponse:
        # FastAPI types a handler's second argument as ``Exception``; the
        # decorator guarantees which one this is.
        error = cast(ApiError, raised)
        return error_response(error.status_code, error.code, error.message, error.context)

    @app.exception_handler(VeritasError)
    async def _veritas_error(_: Request, raised: Exception) -> JSONResponse:
        error = cast(VeritasError, raised)
        status_code, code = _classify(error)
        if status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            _LOG.error(
                "unclassified analysis failure",
                extra={"error": type(error).__name__, "reason": error.message},
            )
        return error_response(status_code, code, error.message, dict(error.context))


def _classify(error: VeritasError) -> tuple[int, str]:
    """Return the status and code ``error`` means."""
    for kind, status_code, code in _STATUS:
        if isinstance(error, kind):
            return status_code, code
    return status.HTTP_500_INTERNAL_SERVER_ERROR, "internal_error"


#: Documented on every route so a generated client knows the failure shape.
ERROR_RESPONSES: Final[dict[int | str, dict[str, object]]] = {
    404: {"model": ErrorOut, "description": "Nothing is stored under that identifier."},
    422: {"model": ErrorOut, "description": "The request was not valid."},
    503: {"model": ErrorOut, "description": "This deployment cannot serve the request."},
}
