"""``GET /findings`` and ``GET /finding/{id}`` - the explorer and the detail page.

**Findings are scoped to one analysis.** ``analysis_id`` selects it directly;
``repository`` selects that repository's most recent one. There is deliberately
no mode that searches every analysis at once: a finding that survives four pushes
exists in four analyses, so a cross-history result set would show one stale
sentence four times, and the reader's next question - *which one is current* -
would have no answer on the page. One analysis is one state of one repository,
which is the only scope in which "these are the findings" is a true sentence.

Filtering, searching, sorting and pagination are :mod:`veritas.api.queries`,
which is pure and knows nothing about HTTP. This module parses parameters and
maps results, and that is all it does.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from veritas.analysis.storage import StoredAnalysis
from veritas.api.dependencies import Provided, Services
from veritas.api.errors import ERROR_RESPONSES, NotFoundError
from veritas.api.mapping import finding_out, parse_finding_id, row_out
from veritas.api.queries import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    FindingQuery,
    SortDirection,
    SortField,
    apply,
)
from veritas.api.schemas.common import Page
from veritas.api.schemas.findings import FindingOut, FindingRowOut
from veritas.core.models.findings import Severity, Verdict
from veritas.shared.errors import DomainValidationError

__all__ = ["router"]

router = APIRouter(tags=["findings"], responses=ERROR_RESPONSES)

# Query parameters as named annotations rather than as call-valued defaults. Two
# reasons and both are practical: the signature below stays readable at a glance,
# and a repeatable parameter can default to ``None`` instead of to a shared
# mutable list.
_AnalysisId = Annotated[
    str | None,
    Query(description="The analysis to explore. Takes precedence over `repository`."),
]
_Repository = Annotated[
    str | None, Query(description="Explore this repository's most recent analysis.")
]
_Search = Annotated[
    str, Query(description="Case-insensitive substring, matched over what is displayed.")
]
_Verdicts = Annotated[list[str] | None, Query(description="Keep these verdicts. Repeatable.")]
_Severities = Annotated[list[str] | None, Query(description="Keep these severities. Repeatable.")]
_RuleIds = Annotated[list[str] | None, Query(description="Keep these rules. Repeatable.")]
_PathPrefix = Annotated[str, Query(description="Keep findings under this path.")]
_ActionableOnly = Annotated[bool, Query(description="Keep only findings that ask a human to act.")]
_Sort = Annotated[
    SortField,
    Query(description="Ordering. `default` is the report's own: most severe and certain first."),
]
_Direction = Annotated[SortDirection, Query(description="Which way the ordering runs.")]
_Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Rows per page.")]
_Offset = Annotated[int, Query(ge=0, description="Rows to skip.")]


@router.get(
    "/findings",
    response_model=Page[FindingRowOut],
    summary="Search, filter and sort the findings of one analysis",
)
def findings(  # noqa: PLR0913, PLR0917 - one parameter per query-string field, by design
    services: Provided,
    analysis_id: _AnalysisId = None,
    repository: _Repository = None,
    q: _Search = "",
    verdict: _Verdicts = None,
    severity: _Severities = None,
    rule_id: _RuleIds = None,
    path_prefix: _PathPrefix = "",
    actionable_only: _ActionableOnly = False,
    sort: _Sort = SortField.DEFAULT,
    direction: _Direction = SortDirection.ASC,
    limit: _Limit = DEFAULT_LIMIT,
    offset: _Offset = 0,
) -> Page[FindingRowOut]:
    """Return one window onto the findings of one analysis.

    Raises:
        NotFoundError: If neither selector names a stored analysis.
        DomainValidationError: If a verdict or severity is not one Veritas has.
    """
    stored = _select(services, analysis_id=analysis_id, repository=repository)
    page = apply(
        stored.findings,
        FindingQuery(
            text=q,
            verdicts=_verdicts(verdict or []),
            severities=_severities(severity or []),
            rule_ids=frozenset(rule_id or ()),
            path_prefix=path_prefix,
            actionable_only=actionable_only,
            sort=sort,
            direction=direction,
            limit=limit,
            offset=offset,
        ),
    )
    return Page.of(
        [row_out(stored.analysis_id, finding) for finding in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/finding/{finding_id}", response_model=FindingOut, summary="One finding, whole")
def finding(services: Provided, finding_id: str) -> FindingOut:
    """Return one finding, addressed as ``{analysis_id}:{fingerprint}``.

    Raises:
        NotFoundError: If the identifier is malformed, names no analysis, or names no
            finding in it. All three are the same answer to a reader following a
            link: there is nothing here.
    """
    parsed = parse_finding_id(finding_id)
    if parsed is None:
        raise NotFoundError("That is not a finding identifier", finding_id=finding_id)
    analysis_id, fingerprint = parsed
    stored = services.store.get(analysis_id)
    if stored is None:
        raise NotFoundError("No analysis is stored under that identifier", analysis_id=analysis_id)
    found = stored.finding(fingerprint)
    if found is None:
        raise NotFoundError(
            "That analysis has no such finding",
            analysis_id=analysis_id,
            fingerprint=fingerprint,
        )
    return finding_out(analysis_id, found)


def _select(
    services: Services, *, analysis_id: str | None, repository: str | None
) -> StoredAnalysis:
    """Return the analysis a request is about.

    Raises:
        NotFoundError: If neither selector names one. A request with no selector at
            all is included: there is no "all findings" scope, and answering with
            an arbitrary analysis would be worse than answering with nothing.
    """
    if analysis_id is not None:
        stored = services.store.get(analysis_id)
        if stored is None:
            raise NotFoundError(
                "No analysis is stored under that identifier", analysis_id=analysis_id
            )
        return stored
    if repository is not None:
        page = services.store.list_analyses(repository=repository, limit=1)
        if page.items:
            return page.items[0]
        raise NotFoundError("That repository has no stored analyses", repository=repository)
    raise NotFoundError("Name an analysis or a repository to explore its findings")


def _verdicts(values: list[str]) -> frozenset[Verdict]:
    """Return the verdicts named, rejecting anything Veritas does not have.

    Raises:
        DomainValidationError: On an unknown verdict. Ignoring it would silently
            widen the result set, and a filter that does not filter is the worst
            kind of wrong answer.
    """
    try:
        return frozenset(Verdict(value) for value in values)
    except ValueError:
        raise DomainValidationError(
            "Unknown verdict", accepted=[item.value for item in Verdict], received=values
        ) from None


def _severities(values: list[str]) -> frozenset[Severity]:
    """Return the severities named.

    Raises:
        DomainValidationError: On an unknown severity.
    """
    try:
        return frozenset(Severity(value) for value in values)
    except ValueError:
        raise DomainValidationError(
            "Unknown severity", accepted=[item.value for item in Severity], received=values
        ) from None
