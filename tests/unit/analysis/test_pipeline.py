"""What the pipeline composes, and what it refuses to invent.

The interesting behaviour is not the sequence - that is three calls in order -
but the two folds at the end: which counters a report carries when two passes
count overlapping things, and what happens to the diagnostics neither pass owns
alone.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tests.documents import build_pipeline
from tests.fakes import InMemorySourceProvider
from veritas.adapters.parsing import PythonAdapter
from veritas.analysis.code import LanguageRegistry, SymbolIndexer
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.analysis.pipeline import AnalysisPipeline, Stage
from veritas.analysis.verification import DEFAULT_RULES, RuleRegistry, VerificationEngine
from veritas.core.models import Verdict
from veritas.shared.errors import SourceUnavailableError

MODULE = '''\
"""A module."""


def fetch(url, timeout_s=60):
    """Fetch a resource.

    Args:
        url: The address.
        timeout: Seconds to wait.
    """
    return url
'''

BROKEN = "def unfinished(\n"

FROZEN = datetime(2026, 8, 5, 9, 0, 0, tzinfo=UTC)


class Recorder:
    """A progress observer that only remembers what it was told."""

    def __init__(self) -> None:
        self.stages: list[Stage] = []
        self.completed = 0

    def stage_started(self, stage: Stage) -> None:
        self.stages.append(stage)

    def finished(self) -> None:
        self.completed += 1


def pipeline(*, max_file_bytes: int = 1_048_576) -> AnalysisPipeline:
    return AnalysisPipeline(
        indexer=SymbolIndexer(LanguageRegistry.of(PythonAdapter()), max_file_bytes=max_file_bytes),
        claims=build_pipeline(),
        engine=VerificationEngine(registry=RuleRegistry.of(*DEFAULT_RULES)),
        clock=lambda: FROZEN,
    )


def provider(files: dict[str, str]) -> InMemorySourceProvider:
    return InMemorySourceProvider({"head": files}, identifier="acme/widgets")


class TestTheReport:
    def test_it_names_what_was_analysed(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        assert outcome.report.target.repository == "acme/widgets"
        assert outcome.report.target.head_revision == "head"
        assert outcome.report.target.is_incremental is False

    def test_the_clock_decides_the_timestamps(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        assert outcome.report.started_at == FROZEN
        assert outcome.report.finished_at == FROZEN

    def test_it_verifies_the_claims_the_documentation_made(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        broken = outcome.report.broken
        assert [finding.rule_id for finding in broken] == ["V002-parameter-missing"]
        assert broken[0].claim.target == "timeout"

    def test_a_full_scan_attaches_no_change_to_a_break(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        assert all(finding.changes == () for finding in outcome.report.broken)

    def test_prefixes_restrict_the_run(self):
        files = {"src/mypkg/client.py": MODULE, "other/mypkg/thing.py": MODULE}
        outcome = pipeline().run(provider(files), "head", prefixes=["src"])
        assert outcome.report.stats.files_scanned == 1


class TestTheCounters:
    def test_files_are_counted_once_despite_two_passes(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        assert outcome.report.stats.files_scanned == 1

    def test_documents_and_claims_come_from_extraction(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        assert outcome.report.stats.documents_scanned == 2
        assert outcome.report.stats.claims_extracted > 0

    def test_symbols_come_from_indexing(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        assert outcome.report.stats.symbols_indexed == 2

    def test_a_skipped_file_is_counted_and_explained(self):
        outcome = pipeline(max_file_bytes=1024).run(
            provider({"src/mypkg/client.py": "X = 1\n" * 500}), "head"
        )
        assert outcome.report.stats.files_skipped == 1
        assert [item.code for item in outcome.diagnostics] == [DiagnosticCode.FILE_TOO_LARGE]


class TestTheDiagnostics:
    def test_one_unparseable_file_produces_one_diagnostic(self):
        outcome = pipeline().run(provider({"src/mypkg/broken.py": BROKEN}), "head")
        assert len(outcome.diagnostics) == 1
        assert outcome.diagnostics[0].code is DiagnosticCode.PARSE_FAILED

    def test_they_are_ordered_by_location(self):
        files = {"src/b.py": BROKEN, "src/a.py": BROKEN}
        outcome = pipeline().run(provider(files), "head")
        located = [item.location for item in outcome.diagnostics]
        assert [str(item.path) for item in located if item is not None] == ["src/a.py", "src/b.py"]

    def test_they_never_reach_the_report(self):
        outcome = pipeline().run(provider({"src/mypkg/broken.py": BROKEN}), "head")
        assert outcome.report.stats.parse_failures == 1
        assert outcome.report.findings == ()


class TestProgress:
    def test_every_stage_is_announced_in_order(self):
        recorder = Recorder()
        pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head", observer=recorder)
        assert recorder.stages == [Stage.INDEXING, Stage.EXTRACTING, Stage.VERIFYING]
        assert recorder.completed == 1

    def test_a_run_without_an_observer_is_silent_rather_than_broken(self):
        outcome = pipeline().run(provider({"src/mypkg/client.py": MODULE}), "head")
        assert outcome.report.verdict_counts[Verdict.VERIFIED_BROKEN] == 1


class TestFailure:
    def test_a_revision_that_cannot_be_listed_ends_the_run(self):
        with pytest.raises(SourceUnavailableError):
            pipeline().run(provider({}), "absent")
