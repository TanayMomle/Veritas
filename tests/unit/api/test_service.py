"""Running an analysis on request: what is resolved, and what is refused."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.api import DEMO, DEMO_IDENTIFIER
from tests.cli import frozen_clock
from veritas.adapters.composition import build_pipeline
from veritas.adapters.storage import InMemoryOutcomeStore
from veritas.analysis.storage import deduplication_key
from veritas.api.service import AnalysisService, resolve_repository
from veritas.shared.config import Settings
from veritas.shared.errors import DomainValidationError, SourceUnavailableError


def service(root: Path | None) -> AnalysisService:
    """Return a service over a real pipeline and an in-memory store."""
    return AnalysisService(
        pipeline=build_pipeline(Settings(), clock=frozen_clock),
        store=InMemoryOutcomeStore(),
        root=root,
    )


class TestResolvingARepository:
    def test_a_plain_name_resolves_beneath_the_root(self, tmp_path: Path):
        (tmp_path / "widgets").mkdir()
        assert resolve_repository(tmp_path, "widgets") == tmp_path / "widgets"

    @pytest.mark.parametrize("name", ["../etc", "..", ".", "", "  ", "a/b", "a\\b", "/etc/passwd"])
    def test_anything_but_a_name_is_refused(self, tmp_path: Path, name: str):
        with pytest.raises((DomainValidationError, SourceUnavailableError)):
            resolve_repository(tmp_path, name)

    def test_a_name_that_is_not_a_directory_is_refused(self, tmp_path: Path):
        (tmp_path / "file.txt").write_text("x", encoding="utf-8")
        with pytest.raises(SourceUnavailableError, match="No repository of that name"):
            resolve_repository(tmp_path, "file.txt")

    def test_a_name_that_does_not_exist_is_refused(self, tmp_path: Path):
        with pytest.raises(SourceUnavailableError):
            resolve_repository(tmp_path, "absent")

    def test_the_refusal_names_what_was_asked_for(self, tmp_path: Path):
        with pytest.raises(SourceUnavailableError) as raised:
            resolve_repository(tmp_path, "absent")
        assert raised.value.context["repository"] == "absent"


class TestRunning:
    def test_it_analyses_and_stores(self):
        analyses = service(DEMO.parent)
        stored = analyses.run(DEMO_IDENTIFIER)
        assert stored.outcome.report.target.repository == DEMO_IDENTIFIER
        assert stored.findings, "the fixture repository produced no findings"

    def test_what_it_returns_is_what_the_store_holds(self):
        analyses = service(DEMO.parent)
        stored = analyses.run(DEMO_IDENTIFIER)
        assert analyses.store.get(stored.analysis_id) == stored

    def test_it_keeps_the_diagnostics_beside_the_report(self):
        stored = service(DEMO.parent).run(DEMO_IDENTIFIER)
        assert stored.diagnostics, "the fixture repository has a file that fails to parse"

    def test_include_restricts_the_analysis(self):
        stored = service(DEMO.parent).run(DEMO_IDENTIFIER, prefixes=("src/",))
        paths = {str(finding.claim.location.path) for finding in stored.findings}
        assert all(path.startswith("src/") for path in paths)

    def test_a_run_is_never_stored_under_a_deduplication_key(self):
        """A working tree can change between two identical requests.

        Returning the earlier answer for the later request would be returning a
        result for files nobody looked at, so the service saves without a key and
        the store has nothing to collapse. Recorded as debt item 34.
        """
        analyses = service(DEMO.parent)
        stored = analyses.run(DEMO_IDENTIFIER)
        key = deduplication_key(stored.outcome.report.target)
        assert analyses.store.find_by_key(key) is None

    def test_without_a_root_it_refuses(self):
        with pytest.raises(SourceUnavailableError, match="does not run analyses"):
            service(None).run(DEMO_IDENTIFIER)
