"""The composition root: which adapters and which rules are in play.

This is the only module in Veritas that knows both what the engine needs and
what satisfies it. Everything below is injected - a language adapter, a document
source, a rule - and nothing below imports what is chosen here. That is the
inversion ``docs/adr/0002-hexagonal-architecture.md`` describes, expressed as one
short file rather than as a framework.

Nothing here decides anything about documentation. Read it as a parts list.
"""

from __future__ import annotations

from pathlib import Path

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
from veritas.analysis.verification import DEFAULT_RULES, RuleRegistry, VerificationEngine
from veritas.shared.config import Settings

__all__ = ["WORKTREE", "build_pipeline", "build_provider"]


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
