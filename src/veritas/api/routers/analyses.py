"""``GET /analyses``, ``GET /analysis/{id}`` and ``POST /analyses``.

The history and the detail page. Reading is always available; running an
analysis is a capability, and the router refuses from the capability report
rather than by discovering at request time that no repository root was
configured.

The singular ``/analysis/{id}`` beside the plural ``/analyses`` is not a
convention slip - it is the shape the dashboard's contract was specified with,
and a URL is not renamed for symmetry once a client can hold one.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status

from veritas.api.capabilities import Capability
from veritas.api.dependencies import Provided
from veritas.api.errors import ERROR_RESPONSES, NotFoundError
from veritas.api.mapping import detail_out, summary_out
from veritas.api.queries import DEFAULT_LIMIT, MAX_LIMIT
from veritas.api.schemas.analysis import AnalysisDetailOut, AnalysisSummaryOut
from veritas.api.schemas.common import Page, Schema
from veritas.shared.logging import get_logger

__all__ = ["AnalysisRequest", "router"]

_LOG = get_logger(__name__)

router = APIRouter(tags=["analyses"], responses=ERROR_RESPONSES)


class AnalysisRequest(Schema):
    """A request to analyse a repository now."""

    repository: str
    include: tuple[str, ...] = ()


@router.get(
    "/analyses",
    response_model=Page[AnalysisSummaryOut],
    summary="Analysis history, newest first",
)
def analyses(
    services: Provided,
    repository: Annotated[str | None, Query(description="Restrict to one repository.")] = None,
    head_revision: Annotated[
        str | None, Query(description="Restrict to analyses of one revision.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[AnalysisSummaryOut]:
    """Return stored analyses, newest first.

    Ordering breaks ties on the identifier, so a page boundary is stable when two
    runs share an instant.
    """
    page = services.store.list_analyses(
        repository=repository, head_revision=head_revision, limit=limit, offset=offset
    )
    return Page.of(
        [summary_out(stored.summary) for stored in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/analysis/{analysis_id}",
    response_model=AnalysisDetailOut,
    summary="One analysis, with everything it could not see",
)
def analysis(services: Provided, analysis_id: str) -> AnalysisDetailOut:
    """Return one analysis.

    Raises:
        NotFoundError: If no analysis is stored under ``analysis_id``.
    """
    stored = services.store.get(analysis_id)
    if stored is None:
        raise NotFoundError("No analysis is stored under that identifier", analysis_id=analysis_id)
    return detail_out(stored)


@router.post(
    "/analyses",
    response_model=AnalysisDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Analyse a repository now",
)
def create_analysis(services: Provided, request: AnalysisRequest) -> AnalysisDetailOut:
    """Run one analysis and return what was stored.

    Synchronous: the request waits for the run. There is no queue and no worker,
    and the read surface does not depend on this endpoint - see
    :mod:`veritas.api.service` for what that costs.

    Raises:
        CapabilityUnavailableError: If this deployment does not run analyses.
        DomainValidationError: If the repository is not named validly.
        SourceUnavailableError: If the repository cannot be read.
        StorageError: If the outcome could not be kept.
    """
    services.require(Capability.ANALYSIS)
    stored = services.analyses.run(request.repository, prefixes=request.include)
    _LOG.info(
        "analysis stored",
        extra={"analysis_id": stored.analysis_id, "repository": request.repository},
    )
    return detail_out(stored)
