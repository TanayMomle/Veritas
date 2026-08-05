"""An outcome store that keeps nothing.

Two callers, and the second is the reason it ships rather than living in the
test suite. Tests get a store with no file and no schema; and an operator who
has not configured a database gets a dashboard that *works* for the session and
says so, instead of a surface that half-loads or a process that refuses to
start. Which of the two is running is reported by ``GET /capabilities`` as
``durable``, so the distinction is visible rather than inferred from an empty
history.

Ordering, pagination and deduplication behave exactly as
:class:`~veritas.adapters.storage.sqlite.SqliteOutcomeStore`, because the same
conformance tests run against both. A fake that agrees with its real counterpart
only by coincidence is a fake that eventually lies.
"""

from __future__ import annotations

from veritas.analysis.pipeline import AnalysisOutcome
from veritas.analysis.storage import (
    OutcomeStore,
    Page,
    RepositorySummary,
    StoredAnalysis,
    analysis_id_for,
    instant_key,
)

__all__ = ["InMemoryOutcomeStore"]


class InMemoryOutcomeStore(OutcomeStore):
    """Analyses held in a dictionary for the life of the process."""

    def __init__(self) -> None:
        self._analyses: dict[str, StoredAnalysis] = {}
        self._keys: dict[str, str] = {}

    def save(self, outcome: AnalysisOutcome, *, key: str | None = None) -> str:
        if key is not None and key in self._keys:
            return self._keys[key]
        report = outcome.report
        analysis_id = analysis_id_for(report.target, report.started_at)
        self._analyses[analysis_id] = StoredAnalysis(analysis_id=analysis_id, outcome=outcome)
        if key is not None:
            self._keys[key] = analysis_id
        return analysis_id

    def get(self, analysis_id: str) -> StoredAnalysis | None:
        return self._analyses.get(analysis_id)

    def find_by_key(self, key: str) -> StoredAnalysis | None:
        analysis_id = self._keys.get(key)
        return None if analysis_id is None else self._analyses.get(analysis_id)

    def list_analyses(
        self,
        *,
        repository: str | None = None,
        head_revision: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Page[StoredAnalysis]:
        matching = [
            stored
            for stored in self._analyses.values()
            if _matches(stored, repository=repository, head_revision=head_revision)
        ]
        matching.sort(key=_newest_first, reverse=True)
        window = matching[offset : offset + limit]
        return Page.of(window, total=len(matching), limit=limit, offset=offset)

    def list_repositories(self) -> tuple[RepositorySummary, ...]:
        grouped: dict[str, list[StoredAnalysis]] = {}
        for stored in self._analyses.values():
            grouped.setdefault(stored.outcome.report.target.repository, []).append(stored)
        return tuple(
            RepositorySummary(
                repository=repository,
                analysis_count=len(analyses),
                latest=max(analyses, key=_newest_first),
            )
            for repository, analyses in sorted(grouped.items())
        )


def _matches(stored: StoredAnalysis, *, repository: str | None, head_revision: str | None) -> bool:
    """Return whether a stored analysis satisfies the listing filters."""
    target = stored.outcome.report.target
    if repository is not None and target.repository != repository:
        return False
    return head_revision is None or target.head_revision == head_revision


def _newest_first(stored: StoredAnalysis) -> tuple[str, str]:
    """Return the ordering key. Reversed by the caller, so ties break on id.

    The instant is compared as the same normalised text SQLite compares, rather
    than as a ``datetime``, so the two stores share one ordering instead of two
    that usually agree.
    """
    return (instant_key(stored.outcome.report.started_at), stored.analysis_id)
