"""What a base revision adds, and what it must not change.

Two claims are under test here, and the second matters more than the first.

**A base revision explains a verdict.** With one, the diff reaches the context,
``Finding.changes`` is populated, and ``V006`` - which reports a break only where
the diff records a removal or a rename - can conclude something for the first
time. That is the whole reason phase 5 touched the engine at all.

**Without one, nothing moved.** Every full-scan behaviour the CLI depends on has
to be exactly what it was: the same findings, the same empty ``changes``, the
same target, the same diagnostics, the same stages. The two CLI snapshots are the
other half of that proof; these are the assertions that say *why* they still
match.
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
from veritas.core.models import ChangeKind, Verdict
from veritas.shared.errors import SourceUnavailableError

FROZEN = datetime(2026, 8, 5, 9, 0, 0, tzinfo=UTC)

BEFORE = '''\
"""A client."""


def fetch(url, timeout=30):
    """Fetch a resource."""
    return url
'''

AFTER = '''\
"""A client."""


def fetch(url, timeout_s=30):
    """Fetch a resource."""
    return url
'''

GUIDE = """\
# Guide

Call `mypkg.client.fetch(url, timeout=30)` to read a resource.
"""

BROKEN = "def unfinished(\n"


class Recorder:
    """A progress observer that only remembers what it was told."""

    def __init__(self) -> None:
        self.stages: list[Stage] = []
        self.completed = 0

    def stage_started(self, stage: Stage) -> None:
        self.stages.append(stage)

    def finished(self) -> None:
        self.completed += 1


def pipeline() -> AnalysisPipeline:
    return AnalysisPipeline(
        indexer=SymbolIndexer(LanguageRegistry.of(PythonAdapter())),
        claims=build_pipeline(),
        engine=VerificationEngine(registry=RuleRegistry.of(*DEFAULT_RULES)),
        clock=lambda: FROZEN,
    )


def repository(
    *, base: dict[str, str] | None = None, head: dict[str, str] | None = None
) -> InMemorySourceProvider:
    """Return a two-revision repository, ``base`` defaulting to the old client."""
    return InMemorySourceProvider(
        {
            "base": {"src/mypkg/client.py": BEFORE, "docs/guide.md": GUIDE} | (base or {}),
            "head": {"src/mypkg/client.py": AFTER, "docs/guide.md": GUIDE} | (head or {}),
        },
        identifier="acme/widgets",
    )


class TestWithABaseRevision:
    def test_the_target_records_both_revisions(self):
        outcome = pipeline().run(repository(), "head", base_revision="base")
        assert outcome.report.target.base_revision == "base"
        assert outcome.report.target.head_revision == "head"
        assert outcome.report.target.is_incremental is True

    def test_a_break_carries_the_edit_that_caused_it(self):
        outcome = pipeline().run(repository(), "head", base_revision="base")
        broken = outcome.report.broken
        assert broken, "the renamed parameter should contradict the documented call"
        kinds = {change.kind for finding in broken for change in finding.changes}
        assert ChangeKind.PARAMETER_RENAMED in kinds

    def test_the_same_analysis_without_a_base_explains_nothing(self):
        outcome = pipeline().run(repository(), "head")
        assert outcome.report.broken
        assert all(finding.changes == () for finding in outcome.report.broken)

    def test_documentation_is_read_at_head_only(self):
        """A claim only the base revision made must not be verified."""
        provider = repository(base={"docs/old.md": GUIDE})
        outcome = pipeline().run(provider, "head", base_revision="base")
        paths = {str(finding.claim.location.path) for finding in outcome.report.findings}
        assert "docs/old.md" not in paths

    def test_a_symbol_removed_between_revisions_is_a_deletion(self):
        provider = repository(head={"src/mypkg/client.py": ""})
        outcome = pipeline().run(provider, "head", base_revision="base")
        removed = [
            change.qualified_name
            for finding in outcome.report.findings
            for change in finding.changes
            if change.kind is ChangeKind.SYMBOL_REMOVED
        ]
        assert "mypkg.client.fetch" in removed

    def test_prefixes_restrict_both_revisions(self):
        provider = repository(
            base={"other/thing.py": BEFORE}, head={"other/thing.py": AFTER}
        )
        outcome = pipeline().run(provider, "head", base_revision="base", prefixes=["src"])
        assert outcome.report.stats.files_scanned == 1

    def test_the_stages_are_still_announced_once_each(self):
        recorder = Recorder()
        pipeline().run(repository(), "head", base_revision="base", observer=recorder)
        assert recorder.stages == [Stage.INDEXING, Stage.EXTRACTING, Stage.VERIFYING]
        assert recorder.completed == 1

    def test_a_base_that_cannot_be_listed_ends_the_run(self):
        with pytest.raises(SourceUnavailableError):
            pipeline().run(repository(), "head", base_revision="absent")


class TestBaseDiagnostics:
    def test_a_failure_at_base_is_reported_once_for_the_run(self):
        provider = repository(base={"src/mypkg/legacy.py": BROKEN})
        outcome = pipeline().run(provider, "head", base_revision="base")
        codes = [item.code for item in outcome.diagnostics]
        assert codes.count(DiagnosticCode.BASE_REVISION_DEGRADED) == 1

    def test_it_names_the_revision_rather_than_a_file_that_is_fine_now(self):
        provider = repository(base={"src/mypkg/legacy.py": BROKEN})
        outcome = pipeline().run(provider, "head", base_revision="base")
        degraded = next(
            item
            for item in outcome.diagnostics
            if item.code is DiagnosticCode.BASE_REVISION_DEGRADED
        )
        assert degraded.subject == "base"
        assert degraded.location is None
        assert "src/mypkg/legacy.py" not in degraded.message

    def test_a_clean_base_produces_no_diagnostic_at_all(self):
        outcome = pipeline().run(repository(), "head", base_revision="base")
        assert outcome.diagnostics == ()

    def test_a_failure_at_head_is_still_reported_against_its_file(self):
        provider = repository(head={"src/mypkg/legacy.py": BROKEN})
        outcome = pipeline().run(provider, "head", base_revision="base")
        failed = [item for item in outcome.diagnostics if item.code is DiagnosticCode.PARSE_FAILED]
        assert [str(item.location.path) for item in failed if item.location] == [
            "src/mypkg/legacy.py"
        ]


class TestWithoutABaseRevision:
    """The full scan must be exactly what it was before phase 5 existed."""

    def test_the_context_carries_no_comparison(self):
        outcome = pipeline().run(repository(), "head")
        assert outcome.report.target.base_revision is None
        assert outcome.report.target.is_incremental is False

    def test_the_findings_are_identical_to_a_run_that_never_saw_a_base(self):
        default = pipeline().run(repository(), "head")
        explicit = pipeline().run(repository(), "head", base_revision=None)
        assert default.report.findings == explicit.report.findings
        assert default.diagnostics == explicit.diagnostics

    def test_existence_still_proves_nothing(self):
        """``V006`` needs change evidence; without a base there is none."""
        provider = repository(head={"src/mypkg/client.py": ""})
        outcome = pipeline().run(provider, "head")
        assert all(
            finding.verdict is not Verdict.VERIFIED_BROKEN
            or finding.rule_id != "V006-symbol-missing"
            for finding in outcome.report.findings
        )
