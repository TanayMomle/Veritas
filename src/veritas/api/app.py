"""The dashboard's HTTP surface, assembled.

An outer adapter and nothing more. It reads stored analyses, renders them as
stable DTOs, and calls :meth:`~veritas.analysis.pipeline.AnalysisPipeline.run`
for the one endpoint that asks for a new one. It cannot verify a claim, extract a
document or derive a piece of evidence, and
``tests/test_architecture.py`` fails the build if a module here ever imports
something that could - the same guard phase 5 put on the GitHub adapter, for the
same reason: a second surface that could compute a finding would eventually
disagree with the first on the run where it mattered.

**Everything is decided at startup.** The store, the pipeline and the capability
report are built once by :func:`create_app` and handed to every request, so
``GET /health`` does not open a database connection and a misconfigured
deployment says so on its first response rather than its hundredth.

The browser origin is a setting, not a wildcard. During development the SPA is
served by Vite on another port and needs the header; in production the built
assets are served from wherever the operator puts them, which may well be the
same origin and need nothing.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Final

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from veritas.analysis.pipeline import Clock
from veritas.analysis.storage import OutcomeStore
from veritas.api.capabilities import API_VERSION
from veritas.api.dependencies import Services, build_services
from veritas.api.errors import install_error_handlers
from veritas.api.routers import ROUTERS
from veritas.shared.config import Settings, load_settings
from veritas.shared.logging import get_logger

__all__ = ["API_PREFIX", "create_app"]

_LOG = get_logger(__name__)

#: Everything is under one prefix so the built dashboard can be served from the
#: same origin without a path collision.
API_PREFIX: Final = "/api"

_DESCRIPTION: Final = (
    "Read-only access to deterministic documentation findings. Every field is one "
    "attribute of a model the analysis engine already decided; nothing here "
    "verifies, extracts or re-derives anything."
)


def create_app(  # noqa: PLR0913 - a composition root takes what it composes
    settings: Settings | None = None,
    *,
    version: str = "",
    repository_root: Path | None = None,
    allowed_origins: tuple[str, ...] = (),
    clock: Clock | None = None,
    store: OutcomeStore | None = None,
    durable: bool | None = None,
) -> FastAPI:
    """Return the dashboard API.

    Args:
        settings: Process configuration. Loaded from the environment when absent.
        version: The Veritas version to report. Read from the package when empty.
        repository_root: Directory repositories may be analysed from. Without
            one, ``POST /analyses`` is reported unavailable and refuses.
        allowed_origins: Browser origins permitted to call the API. Empty means
            same-origin only.
        clock: Injected time source, so a test can pin a report's timestamps.
        store: An already-built store, for tests and for embedding.
        durable: Whether ``store`` survives the process. Required with ``store``.

    Raises:
        StorageError: If a configured durable store could not be opened.
        ConfigurationError: If the environment holds a setting Veritas rejects.
    """
    resolved_settings = load_settings() if settings is None else settings
    services = build_services(
        resolved_settings,
        version=version or _version(),
        repository_root=repository_root,
        clock=clock,
        store=store,
        durable=durable,
    )
    app = FastAPI(
        title="Veritas",
        version=services.capabilities.version,
        description=_DESCRIPTION,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
    )
    app.state.services = services
    if allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(allowed_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["content-type"],
        )
    install_error_handlers(app)
    for router in ROUTERS:
        app.include_router(router, prefix=API_PREFIX)
    _LOG.info(
        "dashboard api ready",
        extra={
            "api_version": API_VERSION,
            "durable": services.durable,
            "store": type(services.store).__name__,
        },
    )
    return app


def services_of(app: FastAPI) -> Services:
    """Return what ``app`` was built with. For tests and for embedding."""
    services: Services = app.state.services
    return services


def _version() -> str:
    """Return the installed Veritas version, or a placeholder if unknown."""
    try:
        return version("veritas")
    except PackageNotFoundError:  # pragma: no cover - only when running from a source tree
        return "0.0.0+unknown"
