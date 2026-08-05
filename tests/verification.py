"""Helpers for the verification tests.

Two shapes of input are needed, and both live here so no test states the wiring
twice.

A **corpus** is a whole repository read through the real pipeline: files are
indexed, documentation is extracted, two revisions are diffed, and the engine
runs over the result. That is what the golden snapshots pin, and it is the only
way to be sure the layers agree about what a claim's subject looks like.

A **hand-built context** is a symbol table written in the test, for exercising
one rule against one shape. It carries a module symbol by default because
ownership is derived from the modules a repository declares, and a table with no
module owns nothing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from tests.documents import build_pipeline
from tests.fakes import InMemorySourceProvider
from veritas.adapters.parsing import PythonAdapter
from veritas.analysis.code import LanguageRegistry, SemanticDiffer, SymbolIndexer
from veritas.analysis.verification import (
    DEFAULT_RULES,
    RuleRegistry,
    VerificationContext,
    VerificationEngine,
    VerificationResult,
)
from veritas.core.models import (
    AnalysisContext,
    ChangeSet,
    Claim,
    ClaimSet,
    SemanticChange,
    SourceLocation,
    Symbol,
    SymbolKind,
    SymbolTable,
)

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "verification"

#: Where the verification fixtures are pretended to live. Qualified names are
#: derived from the path, so both revisions must be read as the same file.
CLIENT_PATH = "src/mypkg/client.py"
API_PATH = "src/mypkg/api.py"
GUIDE_PATH = "docs/guide.md"
HAZARDS_MODULE_PATH = "src/hazards.py"
HAZARDS_DOC_PATH = "docs/hazards.md"


def fixture_source(name: str) -> str:
    """Return the contents of a fixture under ``tests/fixtures/verification``."""
    return (FIXTURE_ROOT / name).read_text(encoding="utf-8")


def engine() -> VerificationEngine:
    """Return the engine wired with every rule Veritas ships."""
    return VerificationEngine(registry=RuleRegistry.of(*DEFAULT_RULES))


def build_context(
    head: Mapping[str, str], base: Mapping[str, str] | None = None
) -> AnalysisContext:
    """Return the context one analysis run would assemble.

    Documentation is always read at head, which is why an author who has already
    corrected a sentence produces a claim that verifies rather than a finding
    that has to be suppressed.
    """
    revisions = {"head": dict(head)}
    if base is not None:
        revisions["base"] = dict(base)
    provider = InMemorySourceProvider(revisions)
    indexer = SymbolIndexer(LanguageRegistry.of(PythonAdapter()))

    head_table = indexer.index(provider, "head").table
    claims = build_pipeline().run(provider, "head", symbols=head_table).claims
    if base is None:
        return AnalysisContext(symbols=head_table, claims=claims)

    base_table = indexer.index(provider, "base").table
    return AnalysisContext(
        symbols=head_table,
        claims=claims,
        changes=SemanticDiffer().diff(base_table, head_table),
        base_symbols=base_table,
    )


def guide_context() -> AnalysisContext:
    """Return the incremental corpus: a stale guide against an edited package."""
    return build_context(
        head={
            CLIENT_PATH: fixture_source("client_after.py"),
            API_PATH: fixture_source("api_after.py"),
            GUIDE_PATH: fixture_source("guide.md"),
        },
        base={
            CLIENT_PATH: fixture_source("client_before.py"),
            API_PATH: fixture_source("api_before.py"),
            GUIDE_PATH: fixture_source("guide.md"),
        },
    )


def hazards_context() -> AnalysisContext:
    """Return the precision corpus: one revision, nothing provable."""
    return build_context(
        head={
            HAZARDS_MODULE_PATH: fixture_source("hazards.py"),
            HAZARDS_DOC_PATH: fixture_source("hazards.md"),
        }
    )


def guide_findings() -> VerificationResult:
    """Return every finding the incremental corpus produces."""
    return engine().verify(guide_context())


def hazards_findings() -> VerificationResult:
    """Return every finding the precision corpus produces. None may be broken."""
    return engine().verify(hazards_context())


def verification_context(
    symbols: Sequence[Symbol] = (),
    *,
    claims: Sequence[Claim] = (),
    changes: Sequence[SemanticChange] = (),
    base: Sequence[Symbol] | None = None,
    module: str | None = "mypkg.client",
) -> VerificationContext:
    """Return a context over hand-written symbols.

    Args:
        symbols: The declarations at head.
        claims: The claims to verify. Rarely needed - most rule tests call
            ``evaluate`` with one claim directly.
        changes: The diff to explain contradictions with.
        base: The declarations at base, when the test is incremental.
        module: A module symbol to add to both revisions, so the table declares
            a root and references into it read as in-scope. ``None`` leaves the
            table without one, which is what an unowned reference looks like.
    """
    head = SymbolTable.build([*symbols, *_module(module)], revision="head")
    base_table = (
        None if base is None else SymbolTable.build([*base, *_module(module)], revision="base")
    )
    return VerificationContext.of(
        AnalysisContext(
            symbols=head,
            claims=ClaimSet.build(claims),
            changes=ChangeSet.build(changes),
            base_symbols=base_table,
        )
    )


def _module(name: str | None) -> tuple[Symbol, ...]:
    """Return the module symbol a hand-built table needs to own a root."""
    if name is None:
        return ()
    return (
        Symbol(
            qualified_name=name,
            kind=SymbolKind.MODULE,
            location=SourceLocation.at(f"src/{name.replace('.', '/')}.py", 1),
        ),
    )
