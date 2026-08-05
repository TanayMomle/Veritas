"""``GET /repositories`` - the overview a reader lands on.

A repository here is a name at least one analysis was filed under, never a
registered entity. There is nothing to create, configure or delete, which is why
this router has one verb.
"""

from __future__ import annotations

from fastapi import APIRouter

from veritas.api.dependencies import Provided
from veritas.api.errors import ERROR_RESPONSES
from veritas.api.mapping import repository_out
from veritas.api.schemas.common import Page
from veritas.api.schemas.repositories import RepositoryOut

__all__ = ["router"]

router = APIRouter(tags=["repositories"], responses=ERROR_RESPONSES)


@router.get(
    "/repositories",
    response_model=Page[RepositoryOut],
    summary="Every repository the store has seen",
)
def repositories(services: Provided) -> Page[RepositoryOut]:
    """Return every repository, by name, with its most recent analysis.

    Unpaginated on purpose. The set is bounded by how many repositories a team
    analyses, a reader wants to see all of them, and a page control over six rows
    is a control that only ever gets in the way. The shape is still a page, so
    adding one later does not change the response type.
    """
    summaries = services.store.list_repositories()
    items = [repository_out(summary) for summary in summaries]
    return Page.of(items, total=len(items), limit=len(items), offset=0)
