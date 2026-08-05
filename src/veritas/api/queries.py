"""Searching, filtering, sorting and paginating findings.

Pure functions over findings the engine already decided. Nothing here reads a
repository, consults a symbol table, or changes a verdict, a severity or a
fingerprint - a query narrows and orders a list, and that is the whole of it.
Keeping it out of the routers is what lets the interesting behaviour be tested
without HTTP, and keeping it out of the store is what lets it be tested without
a database.

Three properties are deliberate.

**Search is substring matching, case-folded, over fields a reader can see.**
There is no ranking, no stemming and no embedding. A reader who types
``timeout`` must be able to predict which rows come back, and a result they
cannot predict is one they cannot trust - the same argument
``docs/adr/0001-deterministic-verification.md`` makes about verdicts, applied to
a search box.

**Filters are unions within a field and intersections across fields.** Selecting
two severities widens; adding a rule narrows. That is what a filter bar looks
like it does.

**Every ordering is total.** Each sort key ends in the finding's own
presentation order, so a page boundary never depends on which findings happened
to compare equal.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

from veritas.analysis.storage import Page
from veritas.core.models.findings import Finding, Severity, Verdict

__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "FindingQuery",
    "SortDirection",
    "SortField",
    "apply",
    "matches",
    "search",
]

#: How many rows a page holds when the caller does not say.
DEFAULT_LIMIT: Final = 50

#: The most rows one request may ask for. A ceiling rather than a preference:
#: an unbounded page is how a dashboard becomes a way to run the server out of
#: memory from a browser address bar.
MAX_LIMIT: Final = 200


class SortField(StrEnum):
    """What a findings table may be ordered by."""

    #: The report's own order: most severe and most certain first, then location.
    #: The default, because it is the order every other Veritas surface uses.
    DEFAULT = "default"
    SEVERITY = "severity"
    VERDICT = "verdict"
    RULE_ID = "rule_id"
    PATH = "path"
    SUBJECT = "subject"


class SortDirection(StrEnum):
    """Which way a sort runs."""

    ASC = "asc"
    DESC = "desc"


@dataclass(frozen=True, slots=True)
class FindingQuery:
    """One request for a window onto a set of findings.

    Attributes:
        text: Case-folded substring to look for. Empty means no search.
        verdicts: Keep only these verdicts. Empty means all.
        severities: Keep only these severities. Empty means all.
        rule_ids: Keep only these rules. Empty means all.
        path_prefix: Keep only findings whose claim is under this path.
        actionable_only: Keep only findings that ask a human to change something.
        sort: What to order by.
        direction: Which way.
        limit: Page size, clamped to :data:`MAX_LIMIT`.
        offset: How many rows to skip.
    """

    text: str = ""
    verdicts: frozenset[Verdict] = field(default_factory=frozenset)
    severities: frozenset[Severity] = field(default_factory=frozenset)
    rule_ids: frozenset[str] = field(default_factory=frozenset)
    path_prefix: str = ""
    actionable_only: bool = False
    sort: SortField = SortField.DEFAULT
    direction: SortDirection = SortDirection.ASC
    limit: int = DEFAULT_LIMIT
    offset: int = 0

    @property
    def window(self) -> tuple[int, int]:
        """Return the clamped ``(limit, offset)`` this query is served with.

        Clamping rather than rejecting: a limit of 5000 is a client asking for
        everything, not a client making a mistake, and the honest answer is a
        full page plus ``has_more``.
        """
        return (max(0, min(self.limit, MAX_LIMIT)), max(0, self.offset))


def matches(finding: Finding, query: FindingQuery) -> bool:
    """Return whether ``finding`` satisfies every filter in ``query``."""
    if query.verdicts and finding.verdict not in query.verdicts:
        return False
    if query.severities and finding.severity not in query.severities:
        return False
    if query.rule_ids and finding.rule_id not in query.rule_ids:
        return False
    if query.actionable_only and not finding.is_actionable:
        return False
    if query.path_prefix and not str(finding.claim.location.path).startswith(query.path_prefix):
        return False
    return not query.text or search(finding, query.text)


def search(finding: Finding, text: str) -> bool:
    """Return whether ``text`` appears anywhere a reader can see it.

    The haystack is exactly the fields the dashboard renders: the sentence, the
    rule, the subject, the documentation text, the path, and the evidence. A
    reader who searches for something they can see on the page and gets nothing
    back has been told the search is broken, whatever it was really looking at.
    """
    needle = text.casefold().strip()
    if not needle:
        return True
    return any(needle in candidate.casefold() for candidate in _haystack(finding))


def _haystack(finding: Finding) -> list[str]:
    """Return every string ``search`` looks in, for one finding."""
    claim = finding.claim
    fields = [
        finding.message,
        finding.rule_id,
        finding.verdict.value,
        finding.severity.value,
        claim.subject,
        claim.raw_text,
        claim.kind.value,
        str(claim.location.path),
        claim.target or "",
        claim.asserted_value or "",
    ]
    for evidence in finding.evidence:
        fields += [evidence.summary, evidence.expected or "", evidence.actual or ""]
    for change in finding.changes:
        fields += [change.kind.value, change.qualified_name]
        fields += [change.before or "", change.after or ""]
    return fields


#: How each sort field reads a finding. Every key ends in ``sort_key``, the
#: finding's own presentation order, so no ordering here is partial. Typed
#: loosely because the tuples differ in shape per field and are only ever
#: compared against others produced by the same function.
_KEYS: Final[dict[SortField, Callable[[Finding], Any]]] = {
    SortField.DEFAULT: lambda finding: finding.sort_key,
    SortField.SEVERITY: lambda finding: (finding.severity.rank, *finding.sort_key),
    SortField.VERDICT: lambda finding: (finding.verdict.value, *finding.sort_key),
    SortField.RULE_ID: lambda finding: (finding.rule_id, *finding.sort_key),
    SortField.PATH: lambda finding: (
        str(finding.claim.location.path),
        finding.claim.location.start_line,
        *finding.sort_key,
    ),
    SortField.SUBJECT: lambda finding: (finding.claim.subject, *finding.sort_key),
}


def apply(findings: Sequence[Finding], query: FindingQuery) -> Page[Finding]:
    """Return the window of ``findings`` that ``query`` asks for.

    ``total`` counts everything that matched, not the page: a reader must be able
    to tell "nothing matched" from "nothing on this page".
    """
    limit, offset = query.window
    matching = [finding for finding in findings if matches(finding, query)]
    ordered = sorted(matching, key=_KEYS[query.sort], reverse=query.direction is SortDirection.DESC)
    return Page.of(ordered[offset : offset + limit], total=len(ordered), limit=limit, offset=offset)
