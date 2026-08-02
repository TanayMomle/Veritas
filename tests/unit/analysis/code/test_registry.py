"""Adapters are injected, never discovered."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from tests.fakes import StaticLanguageAdapter
from veritas.analysis.code import LanguageRegistry
from veritas.shared.errors import ConfigurationError

PYTHON = PurePosixPath("src/mypkg/client.py")
MARKDOWN = PurePosixPath("README.md")


class TestSelection:
    def test_returns_the_adapter_that_claims_the_extension(self):
        adapter = StaticLanguageAdapter()
        assert LanguageRegistry.of(adapter).adapter_for(PYTHON) is adapter

    def test_returns_nothing_for_an_unclaimed_extension(self):
        assert LanguageRegistry.of(StaticLanguageAdapter()).adapter_for(MARKDOWN) is None

    def test_an_empty_registry_supports_nothing(self):
        assert not LanguageRegistry().supports(PYTHON)

    def test_supports_agrees_with_adapter_for(self):
        registry = LanguageRegistry.of(StaticLanguageAdapter())
        assert registry.supports(PYTHON)
        assert not registry.supports(MARKDOWN)

    def test_picks_the_right_adapter_from_several(self):
        python = StaticLanguageAdapter()
        other = StaticLanguageAdapter(language="go", extensions=frozenset({".go"}))
        registry = LanguageRegistry.of(python, other)
        assert registry.adapter_for(PurePosixPath("main.go")) is other


class TestValidation:
    def test_two_adapters_may_not_claim_one_extension(self):
        # Otherwise the symbol table depends on construction order, which is a
        # wrong answer that only reproduces sometimes.
        with pytest.raises(ConfigurationError):
            LanguageRegistry.of(
                StaticLanguageAdapter(),
                StaticLanguageAdapter(language="python2"),
            )

    def test_two_adapters_for_one_language_are_allowed(self):
        # A language split across two adapters is a composition choice, not a
        # collision: they cannot disagree about what the file is.
        registry = LanguageRegistry.of(StaticLanguageAdapter(), StaticLanguageAdapter())
        assert registry.languages == frozenset({"python"})


class TestDescription:
    def test_reports_the_languages_it_covers(self):
        registry = LanguageRegistry.of(
            StaticLanguageAdapter(),
            StaticLanguageAdapter(language="go", extensions=frozenset({".go"})),
        )
        assert registry.languages == frozenset({"python", "go"})
