"""The composition root: which adapters and which rules are in play.

This is the only module in Veritas that knows both what the engine needs and
what satisfies it. Everything below is injected - a language adapter, a document
source, a rule - and nothing below imports what is chosen here. That is the
inversion ``docs/adr/0002-hexagonal-architecture.md`` describes, expressed as one
short file rather than as a framework.

Nothing here decides anything about documentation. Read it as a parts list.

**It lives in ``adapters`` because three entry points now need it.** It was
written for the CLI in phase 4 and lived in ``veritas.cli.wiring``; the dashboard
is the third caller, and ``veritas.api`` may not import ``veritas.cli``. Debt
item 22 set the trigger for this move at exactly that - "the honest fix is a
single shared composition root that both use, taken when a third caller makes it
worth the churn". ``adapters`` is the lowest layer that can hold it: a
composition root must name every concrete implementation, and it is the only
layer both entry points may import. ``veritas.cli.wiring`` re-exports this
module unchanged, so the phase 4 surface and its snapshots are untouched.
"""

from __future__ import annotations

from pathlib import Path

from veritas.adapters.llm import build_llm_provider
from veritas.adapters.llm.transport import Transport
from veritas.adapters.parsing import PythonAdapter, PythonDocstringSource
from veritas.adapters.source import WORKTREE, LocalSourceProvider
from veritas.analysis.code import LanguageRegistry, SymbolIndexer
from veritas.analysis.docs import (
    ClaimPipeline,
    DocstringExtractor,
    DocumentCollector,
    MarkdownCodeExtractor,
    MarkdownProseExtractor,
    MarkdownSource,
)
from veritas.analysis.pipeline import AnalysisPipeline, Clock
from veritas.analysis.remediation import RemediationService
from veritas.analysis.verification import DEFAULT_RULES, RuleRegistry, VerificationEngine
from veritas.shared.config import Settings

__all__ = ["WORKTREE", "build_pipeline", "build_provider", "build_remediation"]


def build_provider(path: Path) -> LocalSourceProvider:
    """Return read-only access to the repository at ``path``.

    Raises:
        SourceUnavailableError: If ``path`` is not an existing directory.
    """
    return LocalSourceProvider(path)


def build_pipeline(settings: Settings, *, clock: Clock | None = None) -> AnalysisPipeline:
    """Return the pipeline one run uses, wired with everything Veritas ships.

    Raises:
        ConfigurationError: If an adapter's install extra is missing.
    """
    indexer = SymbolIndexer(
        registry=LanguageRegistry.of(PythonAdapter()),
        max_file_bytes=settings.max_file_bytes,
    )
    claims = ClaimPipeline(
        collector=DocumentCollector(
            sources=(MarkdownSource(), PythonDocstringSource()),
            max_file_bytes=settings.max_file_bytes,
        ),
        extractors=(MarkdownCodeExtractor(), MarkdownProseExtractor()),
        docstrings=DocstringExtractor(),
    )
    engine = VerificationEngine(registry=RuleRegistry.of(*DEFAULT_RULES))
    if clock is None:
        return AnalysisPipeline(indexer=indexer, claims=claims, engine=engine)
    return AnalysisPipeline(indexer=indexer, claims=claims, engine=engine, clock=clock)


def build_remediation(
    settings: Settings, *, transport: Transport | None = None
) -> RemediationService | None:
    """Return the remediation stage, or ``None`` when it is switched off.

    Deliberately not part of :func:`build_pipeline`. An analysis is
    deterministic, offline and free; remediation is a paid network call that may
    fail, and folding it into the sequence every surface runs would make those
    three properties depend on a setting. A caller that wants a drafted patch
    runs this stage after the pipeline, the way the pull-request publisher runs
    after it.

    ``None`` rather than a no-op generator, so a caller cannot silently believe
    it is drafting fixes that a disabled deployment is quietly dropping.

    Raises:
        ConfigurationError: If remediation is enabled and its provider is
            unusable - an unknown name, or a missing credential.
    """
    if not settings.remediation_enabled:
        return None
    return RemediationService(provider=build_llm_provider(settings, transport=transport))
