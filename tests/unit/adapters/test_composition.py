"""The composition root moved; the surface that used to hold it did not change.

Phase 6 moved ``build_pipeline`` and ``build_provider`` out of
``veritas.cli.wiring`` and into ``veritas.adapters.composition``, because the
dashboard is the third caller and ``veritas.api`` may not import ``veritas.cli``
(progress register, debt 22). These tests exist so that move stays a move: the
CLI's import path keeps working, and both paths hand back the same parts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from veritas.adapters import composition
from veritas.adapters.source import LocalSourceProvider
from veritas.analysis.pipeline import AnalysisPipeline
from veritas.cli import wiring
from veritas.shared.config import Settings
from veritas.shared.errors import SourceUnavailableError


class TestTheCliSurfaceIsUnchanged:
    def test_the_names_are_the_same_objects(self):
        assert wiring.build_pipeline is composition.build_pipeline
        assert wiring.build_provider is composition.build_provider
        assert wiring.WORKTREE == composition.WORKTREE

    def test_the_exported_surface_is_the_same(self):
        assert set(wiring.__all__) == set(composition.__all__)


class TestBuildingTheParts:
    def test_it_returns_a_pipeline(self):
        assert isinstance(composition.build_pipeline(Settings()), AnalysisPipeline)

    def test_an_injected_clock_is_used(self):
        moment = object()

        def clock():
            return moment

        assert composition.build_pipeline(Settings(), clock=clock).clock is clock

    def test_without_a_clock_the_pipeline_keeps_its_own(self):
        assert composition.build_pipeline(Settings()).clock is not None

    def test_the_file_ceiling_reaches_the_indexer(self):
        pipeline = composition.build_pipeline(Settings(max_file_bytes=4096))
        assert pipeline.indexer.max_file_bytes == 4096

    def test_it_returns_a_provider_for_a_directory(self, tmp_path: Path):
        assert isinstance(composition.build_provider(tmp_path), LocalSourceProvider)

    def test_a_missing_directory_is_refused(self, tmp_path: Path):
        with pytest.raises(SourceUnavailableError):
            composition.build_provider(tmp_path / "absent")
