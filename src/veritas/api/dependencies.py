"""What a request is given, and where it comes from.

One container, built once when the app is created and handed to every router.
FastAPI's ``Depends`` graph is deliberately shallow here: the objects a request
needs - a store, a pipeline, a capability report - are process-wide and
stateless, and rebuilding them per request would open a database connection to
answer ``GET /health``.

**The store is chosen from configuration, and what was chosen is reported.**
``VERITAS_DATABASE_URL`` decides; a ``sqlite://`` URL gets a file on disk, and
anything else gets a store that keeps nothing and says so through
``GET /capabilities``. Refusing to start would be the wrong answer - a reader
with no database configured should see a working dashboard that explains what is
missing, not a process that will not boot.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final

from fastapi import Depends, Request

from veritas.adapters.composition import build_pipeline
from veritas.adapters.storage import InMemoryOutcomeStore, SqliteOutcomeStore
from veritas.analysis.pipeline import AnalysisPipeline, Clock
from veritas.analysis.storage import OutcomeStore
from veritas.api.capabilities import CapabilityReport, describe
from veritas.api.errors import CapabilityUnavailableError
from veritas.api.service import AnalysisService
from veritas.shared.config import Settings
from veritas.shared.errors import ConfigurationError
from veritas.shared.logging import get_logger

_LOG = get_logger(__name__)

__all__ = [
    "MEMORY_URL",
    "Provided",
    "Services",
    "build_services",
    "current",
    "store_for",
]

#: The database URL that means "keep nothing". Named rather than implied, so an
#: operator who wants an ephemeral dashboard can ask for one instead of
#: discovering it by mistyping a path.
MEMORY_URL: Final = "memory://"

_SQLITE_PREFIXES: Final = ("sqlite:///", "sqlite://")


@dataclass(frozen=True, slots=True)
class Services:
    """Everything a request may be given.

    Attributes:
        settings: Process configuration.
        store: Where analyses are read from and written to.
        pipeline: The engine, for the one endpoint that runs it.
        analyses: Runs an analysis on request.
        capabilities: What this deployment can do, decided at startup.
        durable: Whether the store survives the process.
    """

    settings: Settings
    store: OutcomeStore
    #: ``None`` where the ``parsing`` extra is absent. The dashboard's read
    #: surface does not need an engine, and a deployment that only reads stored
    #: analyses must not fail to start because it cannot build one.
    pipeline: AnalysisPipeline | None
    analyses: AnalysisService
    capabilities: CapabilityReport
    durable: bool

    def require(self, capability: str) -> None:
        """Refuse a request this deployment cannot serve.

        Raises:
            CapabilityUnavailableError: With the detail that names the setting.
        """
        reported = self.capabilities.get(capability)
        if reported is None:
            raise CapabilityUnavailableError(capability, f"{capability} is not a known capability.")
        if not reported.available:
            raise CapabilityUnavailableError(capability, reported.detail)


def store_for(settings: Settings) -> tuple[OutcomeStore, bool]:
    """Return the store ``settings`` asks for, and whether it is durable.

    Raises:
        StorageError: If a durable store was asked for and could not be opened.
            A configured database that cannot be reached is a failure to report,
            not a reason to silently serve an empty history.
    """
    url = settings.database_url.strip()
    if url == MEMORY_URL or not url:
        return InMemoryOutcomeStore(), False
    for prefix in _SQLITE_PREFIXES:
        if url.startswith(prefix):
            return SqliteOutcomeStore(Path(url[len(prefix) :])), True
    # An unrecognised URL is not a reason to refuse to start; it is a reason to
    # say so. Postgres is the URL an operator will try first, and a dashboard
    # that explains "not supported, history is in memory" is more useful than one
    # that will not boot.
    return InMemoryOutcomeStore(), False


def build_services(  # noqa: PLR0913 - a composition root takes what it composes
    settings: Settings,
    *,
    version: str,
    repository_root: Path | None,
    clock: Clock | None = None,
    store: OutcomeStore | None = None,
    durable: bool | None = None,
) -> Services:
    """Return the services one app serves requests from.

    Args:
        settings: Process configuration.
        version: The Veritas version being served.
        repository_root: Where repositories may be analysed from, or ``None``.
        clock: Injected time source, so a test can pin a report's timestamps.
        store: An already-built store, for tests and for embedding.
        durable: Whether ``store`` survives the process. Required with ``store``.
    """
    resolved_store, resolved_durable = (
        (store, bool(durable)) if store is not None else store_for(settings)
    )
    pipeline = _pipeline(settings, clock)
    return Services(
        settings=settings,
        store=resolved_store,
        pipeline=pipeline,
        analyses=AnalysisService(pipeline=pipeline, store=resolved_store, root=repository_root),
        capabilities=describe(
            settings,
            resolved_store,
            version=version,
            durable=resolved_durable,
            analysis_root=None if repository_root is None else str(repository_root),
            engine=pipeline is not None,
        ),
        durable=resolved_durable,
    )


def _pipeline(settings: Settings, clock: Clock | None) -> AnalysisPipeline | None:
    """Return the engine, or ``None`` where this install cannot build one.

    ``PythonAdapter`` raises in its constructor without the ``parsing`` extra,
    which would make ``create_app`` fail before ``GET /capabilities`` could
    explain the very thing that was missing. Reading stored analyses needs no
    engine at all, so the absence is recorded and reported rather than fatal.
    """
    try:
        return build_pipeline(settings, clock=clock)
    except ConfigurationError:
        _LOG.warning("the analysis engine is unavailable; the dashboard will read only")
        return None


def current(request: Request) -> Services:
    """Return the services the running app was built with."""
    services: Services = request.app.state.services
    return services


#: What a router annotates a parameter with to be handed the services.
Provided = Annotated[Services, Depends(current)]
