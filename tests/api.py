"""Helpers for the dashboard tests.

Every API test drives the real application: the real routers, the real query
functions, the real store. What is faked is time - a report carries timestamps
and a snapshot cannot compare against a clock - and, where a test is about
history rather than about analysis, the outcomes themselves.

The one real outcome comes from :func:`tests.cli.analyse`, over the fixture
repository the CLI snapshots already pin. Reusing it is deliberate: it means the
dashboard is asserted against the same findings the command line renders, so a
divergence between the two surfaces fails a test rather than a review.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.cli import DEMO_REPOSITORY, analyse, frozen_clock
from tests.factories import make_claim, make_evidence, make_finding
from veritas.adapters.storage import InMemoryOutcomeStore
from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.analysis.storage import OutcomeStore, StoredAnalysis
from veritas.api.app import create_app
from veritas.core.models.analysis import AnalysisReport, AnalysisStats, AnalysisTarget
from veritas.core.models.findings import Finding, Severity, Verdict
from veritas.shared.config import Settings

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "api"

#: The repository every real analysis in these tests is taken from.
DEMO = DEMO_REPOSITORY

#: What the fixture repository is called in a report, and therefore in a URL.
DEMO_IDENTIFIER = "repo"


def demo_outcome() -> AnalysisOutcome:
    """Return the outcome the CLI snapshots are taken from."""
    return analyse(DEMO)


def build_app(
    store: OutcomeStore | None = None,
    *,
    settings: Settings | None = None,
    repository_root: Path | None = None,
    durable: bool = True,
) -> FastAPI:
    """Return an application serving ``store``."""
    return create_app(
        settings or Settings(),
        version="0.1.0",
        repository_root=repository_root,
        store=store if store is not None else InMemoryOutcomeStore(),
        durable=durable,
        clock=frozen_clock,
    )


def client(
    store: OutcomeStore | None = None,
    *,
    settings: Settings | None = None,
    repository_root: Path | None = None,
    durable: bool = True,
) -> TestClient:
    """Return a test client over an application serving ``store``."""
    return TestClient(
        build_app(store, settings=settings, repository_root=repository_root, durable=durable)
    )


def populated(*outcomes: AnalysisOutcome) -> InMemoryOutcomeStore:
    """Return an in-memory store holding ``outcomes``."""
    store = InMemoryOutcomeStore()
    for outcome in outcomes:
        store.save(outcome)
    return store


def stored(store: OutcomeStore, outcome: AnalysisOutcome) -> StoredAnalysis:
    """Save ``outcome`` and return it as the store holds it."""
    analysis_id = store.save(outcome)
    found = store.get(analysis_id)
    assert found is not None, "a saved analysis was not readable"
    return found


def make_outcome(
    *,
    repository: str = "acme/widgets",
    head_revision: str | None = "head",
    base_revision: str | None = None,
    findings: Sequence[Finding] = (),
    diagnostics: Sequence[Diagnostic] = (),
    started_at: datetime | None = None,
    stats: AnalysisStats | None = None,
) -> AnalysisOutcome:
    """Return a synthetic outcome, for tests about history rather than analysis."""
    start = started_at or datetime(2026, 8, 5, 9, 0, tzinfo=UTC)
    report = AnalysisReport.build(
        target=AnalysisTarget(
            repository=repository, head_revision=head_revision, base_revision=base_revision
        ),
        started_at=start,
        finished_at=start + timedelta(seconds=1),
        findings=findings,
        stats=stats or AnalysisStats(files_scanned=2, symbols_indexed=7, claims_extracted=4),
    )
    return AnalysisOutcome(report=report, diagnostics=tuple(diagnostics))


def make_diagnostic(
    code: DiagnosticCode = DiagnosticCode.PARSE_FAILED,
    message: str = "File contains a syntax error and was not indexed",
    subject: str | None = None,
) -> Diagnostic:
    """Return a diagnostic without a location."""
    return Diagnostic(code=code, message=message, subject=subject)


def broken(
    *,
    rule_id: str = "V001-signature-mismatch",
    subject: str = "mypkg.client.Client.fetch",
    path: str = "README.md",
    line: int = 42,
    severity: Severity = Severity.HIGH,
    message: str = "Parameter timeout of mypkg.client.Client.fetch was renamed to timeout_s.",
) -> Finding:
    """Return a proven break, with the citation the model requires."""
    return make_finding(
        claim=make_claim(subject=subject, path=path, line=line, raw_text=f"See `{subject}`."),
        verdict=Verdict.VERIFIED_BROKEN,
        severity=severity,
        rule_id=rule_id,
        message=message,
        evidence=(make_evidence(expected="timeout=30", actual="timeout_s=60"),),
    )


def unverifiable(
    *,
    rule_id: str = "V000-unverifiable",
    subject: str = "mypkg.client.Client.close",
    path: str = "docs/guide.md",
    line: int = 7,
    message: str = "No rule could answer this claim.",
) -> Finding:
    """Return an abstention."""
    return make_finding(
        claim=make_claim(subject=subject, path=path, line=line, raw_text=f"See `{subject}`."),
        verdict=Verdict.UNVERIFIABLE,
        severity=Severity.LOW,
        rule_id=rule_id,
        message=message,
        evidence=(),
    )


def read_snapshot(name: str) -> str:
    """Return a recorded response."""
    return (FIXTURE_ROOT / name).read_text(encoding="utf-8")


def write_snapshot(name: str, content: str) -> None:
    """Overwrite a recorded response. Used only by the regenerator."""
    FIXTURE_ROOT.mkdir(parents=True, exist_ok=True)
    (FIXTURE_ROOT / name).write_text(content, encoding="utf-8", newline="\n")
