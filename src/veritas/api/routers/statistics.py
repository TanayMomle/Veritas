"""``GET /statistics`` - what a repository's stored analyses add up to.

Every number is a count of findings the engine already decided. The scopes are
not mixed: the trend spans stored history, the breakdowns describe the latest
analysis only, and :mod:`veritas.api.statistics` says why.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from veritas.api.dependencies import Provided
from veritas.api.errors import ERROR_RESPONSES
from veritas.api.schemas.statistics import StatisticsOut
from veritas.api.statistics import statistics_for

__all__ = ["TREND_LIMIT", "router"]

#: How many analyses a trend covers. A chart, not an archive - and it bounds
#: how many stored documents one request decodes.
TREND_LIMIT = 30

router = APIRouter(tags=["statistics"], responses=ERROR_RESPONSES)


@router.get("/statistics", response_model=StatisticsOut, summary="Aggregates over stored analyses")
def statistics(
    services: Provided,
    repository: Annotated[
        str | None,
        Query(description="Restrict to one repository. Omit for every stored analysis."),
    ] = None,
    limit: Annotated[
        int, Query(ge=1, le=TREND_LIMIT, description="Analyses the trend covers.")
    ] = TREND_LIMIT,
) -> StatisticsOut:
    """Return the counts, the coverage and the trend.

    An empty result is a real answer, not a 404: a repository with no analyses
    and a repository that does not exist look the same from here, and inventing a
    distinction the store cannot make would be a lie.
    """
    page = services.store.list_analyses(repository=repository, limit=limit)
    # ``page.total`` rather than the window: the trend is bounded so one request
    # decodes a fixed number of documents, and a reader counting stored runs must
    # not be shown that bound as the answer.
    return statistics_for(page.items, repository=repository, total=page.total)
