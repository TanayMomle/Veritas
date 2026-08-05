"""Running an analysis because a browser asked for one.

Three steps and no judgement: resolve which directory was meant, call
:meth:`~veritas.analysis.pipeline.AnalysisPipeline.run` exactly once, keep what
it returned. Nothing here indexes, diffs, extracts or verifies anything - the
same property ``tests/test_architecture.py`` already enforces for the GitHub
workflow, and now enforces here.

**A repository is named, never pathed.** The request carries a name, and the
name is resolved beneath one directory an operator configured. An HTTP endpoint
that took a filesystem path would be a way to read any file on the host through
a browser, and no amount of validation makes that a feature. Without
``VERITAS_REPOSITORY_ROOT`` the endpoint is not offered at all, which
``GET /capabilities`` reports rather than discovering at request time.

**The run is synchronous and the request waits.** There is no queue and no
worker, deliberately: a job runner is a second execution model with its own
failure modes, and the dashboard's read surface does not depend on this endpoint
at all. The cost is real and recorded - ``analysis_timeout_seconds`` is still
unenforced (debt item 18), so a pathological repository holds a connection.

**A working-tree scan is never deduplicated.** The store can collapse two
requests for one target into one analysis, and the machinery for it ships
(:func:`~veritas.analysis.storage.deduplication_key`), but it is correct only for
a target that cannot change underneath it. What this endpoint analyses is a
working tree, whose contents may differ between two identical requests, so
returning the earlier answer for the later request would be returning a result
for files nobody looked at. Recorded as debt item 34.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from veritas.adapters.composition import WORKTREE, build_provider
from veritas.analysis.pipeline import AnalysisPipeline
from veritas.analysis.storage import OutcomeStore, StoredAnalysis
from veritas.shared.errors import (
    ConfigurationError,
    DomainValidationError,
    SourceUnavailableError,
    StorageError,
)
from veritas.shared.logging import get_logger
from veritas.shared.paths import is_within

__all__ = ["AnalysisService", "resolve_repository"]

_LOG = get_logger(__name__)


def resolve_repository(root: Path, repository: str) -> Path:
    """Return the directory ``repository`` names beneath ``root``.

    Accepts a single path segment - the name the dashboard lists - and nothing
    that could reach outside the root. Both checks are kept: the segment rule
    rejects the obvious traversal, and :func:`~veritas.shared.paths.is_within`
    rejects a symlink that resolves out of the tree, which the segment rule
    cannot see.

    Raises:
        DomainValidationError: If ``repository`` is not a plain name.
        SourceUnavailableError: If it does not resolve to a directory inside
            ``root``.
    """
    name = repository.strip()
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        raise DomainValidationError(
            "A repository is named by a single directory beneath the configured root",
            repository=repository,
        )
    candidate = root / name
    if not is_within(root, candidate) or not candidate.is_dir():
        raise SourceUnavailableError(
            "No repository of that name is available", repository=name, root=str(root)
        )
    return candidate


@dataclass(frozen=True, slots=True)
class AnalysisService:
    """Runs one analysis on request and keeps the result.

    Attributes:
        pipeline: The engine. Called, never reimplemented. ``None`` where the
            ``parsing`` extra is absent - reading stored analyses needs no
            engine, so a deployment without one still serves everything else.
        store: Where the outcome goes.
        root: The directory repositories are named beneath. ``None`` when
            running an analysis is not offered by this deployment.

    Neither ``None`` is normally reached: the router refuses first, from the
    capability report. Both are checked anyway, because a capability report and
    a guard that disagreed would fail as an ``AttributeError``.
    """

    pipeline: AnalysisPipeline | None
    store: OutcomeStore
    root: Path | None = None

    def run(self, repository: str, *, prefixes: tuple[str, ...] = ()) -> StoredAnalysis:
        """Analyse ``repository`` and return what was stored.

        Raises:
            ConfigurationError: If this install cannot build an engine.
            DomainValidationError: If the repository is not named validly.
            SourceUnavailableError: If it cannot be read, or if this deployment
                offers no root to look under.
            StorageError: If the outcome could not be kept.
        """
        if self.pipeline is None:
            raise ConfigurationError(
                "Analysis needs the 'parsing' extra: pip install 'veritas[parsing]'",
                missing="tree-sitter",
            )
        if self.root is None:
            raise SourceUnavailableError(
                "This deployment does not run analyses; no repository root is configured"
            )
        path = resolve_repository(self.root, repository)
        provider = build_provider(path)
        _LOG.info("analysing on request", extra={"repository": provider.identifier})

        outcome = self.pipeline.run(provider, WORKTREE, prefixes=prefixes)
        analysis_id = self.store.save(outcome)
        stored = self.store.get(analysis_id)
        if stored is None:
            raise StorageError(
                "The analysis was saved and could not be read back", analysis_id=analysis_id
            )
        return stored
