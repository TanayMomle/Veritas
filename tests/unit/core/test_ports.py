"""The ports are contracts. These tests prove they are implementable and closed.

Fake implementations here double as the reference shape every real adapter must
match, and as proof that the engine can be exercised with no parser, no network
and no database.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import PurePosixPath

import pytest

from tests.factories import make_claim, make_finding, make_report, make_symbol
from veritas.core.models import (
    AnalysisContext,
    AnalysisReport,
    Claim,
    ClaimKind,
    Document,
    DocumentKind,
    Finding,
    SuggestedFix,
    Symbol,
    SymbolTable,
)
from veritas.core.ports import (
    ClaimExtractor,
    ClaimVerifier,
    FixGenerator,
    LanguageAdapter,
    ReportPublisher,
    ReportStore,
    SourceProvider,
)

PORTS = [
    ClaimExtractor,
    ClaimVerifier,
    FixGenerator,
    LanguageAdapter,
    ReportPublisher,
    ReportStore,
    SourceProvider,
]


class FakeLanguageAdapter(LanguageAdapter):
    @property
    def language(self) -> str:
        return "python"

    @property
    def file_extensions(self) -> frozenset[str]:
        return frozenset({".py"})

    def parse(self, path: PurePosixPath, source: str) -> tuple[Symbol, ...]:
        return (make_symbol(f"{path.stem}.{source.strip() or 'empty'}"),)


class FakeClaimExtractor(ClaimExtractor):
    @property
    def name(self) -> str:
        return "fake"

    @property
    def supported_kinds(self) -> frozenset[DocumentKind]:
        return frozenset({DocumentKind.MARKDOWN})

    def extract(self, document: Document) -> tuple[Claim, ...]:
        return (make_claim(path=str(document.path)),)


class FakeClaimVerifier(ClaimVerifier):
    @property
    def rule_id(self) -> str:
        return "V001-fake"

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return frozenset({ClaimKind.SYMBOL_EXISTS})

    def verify(self, claim: Claim, context: AnalysisContext) -> Finding | None:
        return None if context.symbols.resolve(claim.subject) else make_finding(claim=claim)


class FakeFixGenerator(FixGenerator):
    @property
    def name(self) -> str:
        return "fake"

    def generate(self, finding: Finding, document: Document) -> SuggestedFix | None:
        del document
        return SuggestedFix(
            location=finding.claim.location,
            original=finding.claim.raw_text,
            replacement=f"{finding.claim.raw_text} (corrected)",
            rationale="fake",
        )


class FakeSourceProvider(SourceProvider):
    @property
    def identifier(self) -> str:
        return "acme/widgets"

    def list_files(self, revision: str, prefixes: Sequence[str] = ()) -> tuple[PurePosixPath, ...]:
        del revision, prefixes
        return (PurePosixPath("README.md"),)

    def read_text(self, path: PurePosixPath, revision: str) -> str | None:
        del revision
        return "content" if str(path) == "README.md" else None

    def changed_paths(self, base_revision: str, head_revision: str) -> tuple[PurePosixPath, ...]:
        del base_revision, head_revision
        return (PurePosixPath("README.md"),)


class FakeReportStore(ReportStore):
    def __init__(self) -> None:
        self._saved: dict[str, AnalysisReport] = {}

    def save(self, report: AnalysisReport) -> str:
        report_id = str(len(self._saved))
        self._saved[report_id] = report
        return report_id

    def get(self, report_id: str) -> AnalysisReport | None:
        return self._saved.get(report_id)

    def list_for_repository(
        self, repository: str, *, limit: int = 50, offset: int = 0
    ) -> Sequence[AnalysisReport]:
        matching = [
            report for report in self._saved.values() if report.target.repository == repository
        ]
        return matching[offset : offset + limit]


class FakeReportPublisher(ReportPublisher):
    def __init__(self) -> None:
        self.delivered: dict[str, Finding] = {}

    @property
    def name(self) -> str:
        return "fake"

    def publish(self, report: AnalysisReport) -> None:
        for finding in report:
            self.delivered[finding.fingerprint] = finding


@pytest.mark.parametrize("port", PORTS)
def test_ports_are_abstract(port):
    with pytest.raises(TypeError):
        port()


class TestDefaultBehaviour:
    def test_language_adapter_dispatches_on_extension(self):
        adapter = FakeLanguageAdapter()
        assert adapter.supports(PurePosixPath("src/client.py"))
        assert adapter.supports(PurePosixPath("src/Client.PY"))
        assert not adapter.supports(PurePosixPath("README.md"))

    def test_extractor_dispatches_on_document_kind(self):
        extractor = FakeClaimExtractor()
        assert extractor.supports(Document.create("README.md", "x"))
        assert not extractor.supports(Document.create("src/client.py", "x", DocumentKind.DOCSTRING))

    def test_verifier_dispatches_on_claim_kind(self):
        verifier = FakeClaimVerifier()
        assert verifier.supports(make_claim(kind=ClaimKind.SYMBOL_EXISTS))
        assert not verifier.supports(make_claim(kind=ClaimKind.PROSE))


class TestEngineRunsWithoutInfrastructure:
    def test_a_full_cycle_uses_only_hand_built_objects(self):
        source = FakeSourceProvider()
        adapter = FakeLanguageAdapter()
        extractor = FakeClaimExtractor()
        verifier = FakeClaimVerifier()
        store = FakeReportStore()
        publisher = FakeReportPublisher()

        paths = source.list_files("HEAD")
        symbols = [
            symbol
            for path in paths
            for symbol in adapter.parse(path, source.read_text(path, "HEAD") or "")
        ]
        claims = [
            claim
            for path in paths
            for claim in extractor.extract(
                Document.create(path, source.read_text(path, "HEAD") or "")
            )
        ]
        context = AnalysisContext(symbols=SymbolTable.build(symbols))
        findings = tuple(
            finding for claim in claims if (finding := verifier.verify(claim, context)) is not None
        )
        report = make_report(findings=findings)

        publisher.publish(report)
        report_id = store.save(report)

        assert len(findings) == 1
        assert store.get(report_id) is not None
        assert len(store.list_for_repository("acme/widgets")) == 1
        assert set(publisher.delivered) == {findings[0].fingerprint}

    def test_publishing_twice_is_idempotent_by_fingerprint(self):
        publisher = FakeReportPublisher()
        report = make_report(findings=(make_finding(),))
        publisher.publish(report)
        publisher.publish(report)
        assert len(publisher.delivered) == 1

    def test_store_returns_none_for_an_unknown_report(self):
        assert FakeReportStore().get("missing") is None
