"""``GET /capabilities`` and ``GET /health``.

The two endpoints a client calls before it calls anything else, and the only two
that answer without touching the store. That is deliberate for ``/health``: a
liveness check that fails because a database is slow cannot distinguish a slow
database from a dead process, and restarting is the wrong response to the first.
"""

from __future__ import annotations

from fastapi import APIRouter

from veritas.api.dependencies import Provided
from veritas.api.schemas.capabilities import CapabilitiesOut, HealthOut

__all__ = ["router"]

router = APIRouter(tags=["service"])


@router.get(
    "/capabilities",
    response_model=CapabilitiesOut,
    summary="What this deployment can do",
)
def capabilities(services: Provided) -> CapabilitiesOut:
    """Return every optional behaviour, with the reason it is on or off."""
    return services.capabilities.to_out()


@router.get("/health", response_model=HealthOut, summary="Whether the service is answering")
def health(services: Provided) -> HealthOut:
    """Return the service status, versions and capabilities.

    Answers from state decided at startup, so it stays a liveness check rather
    than becoming a slower readiness check for the store.
    """
    reported = services.capabilities.to_out()
    return HealthOut(
        status="ok",
        version=reported.version,
        report_schema_version=reported.report_schema_version,
        api_version=reported.api_version,
        capabilities=list(reported.capabilities),
    )
