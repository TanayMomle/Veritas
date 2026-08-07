"""Capability detection, and the reason that travels with every answer."""

from __future__ import annotations

from pathlib import Path

import pytest

from veritas.adapters.storage import InMemoryOutcomeStore, SqliteOutcomeStore
from veritas.api import capabilities
from veritas.api.capabilities import Capability, describe
from veritas.api.dependencies import MEMORY_URL, store_for
from veritas.shared.config import Settings
from veritas.shared.errors import ConfigurationError


def report(settings: Settings | None = None, *, durable: bool = True, root: str | None = "/repos"):
    """Return a capability report for the deployment described."""
    return describe(
        settings or Settings(),
        InMemoryOutcomeStore(),
        version="0.1.0",
        durable=durable,
        analysis_root=root,
    )


class TestEveryAnswerExplainsItself:
    @pytest.mark.parametrize("durable", [True, False])
    def test_every_capability_carries_a_reason_in_both_states(self, durable: bool):
        for capability in report(durable=durable).capabilities:
            assert capability.detail.strip(), f"{capability.name} says nothing"

    def test_the_names_are_the_ones_a_client_looks_for(self):
        names = {capability.name for capability in report().capabilities}
        assert names == {
            Capability.PERSISTENCE,
            Capability.HISTORY,
            Capability.ANALYSIS,
            Capability.REVISION_COMPARISON,
            Capability.REMEDIATION,
            Capability.EMBEDDINGS,
        }

    def test_an_unknown_capability_is_not_reported_as_available(self):
        assert not report().available("time-travel")


class TestHistory:
    def test_a_durable_store_can_show_history(self):
        assert report(durable=True).available(Capability.HISTORY)

    def test_an_ephemeral_store_cannot_and_names_the_setting(self):
        found = report(durable=False).get(Capability.HISTORY)
        assert found is not None
        assert not found.available
        assert "VERITAS_DATABASE_URL" in found.detail

    def test_persistence_is_available_either_way_and_says_which(self):
        """A dashboard with no database still works; it must not claim durability."""
        ephemeral = report(durable=False).get(Capability.PERSISTENCE)
        assert ephemeral is not None
        assert ephemeral.available
        assert "lost when the process stops" in ephemeral.detail


class TestAnalysis:
    def test_without_a_root_it_is_refused_and_names_the_setting(self):
        found = report(root=None).get(Capability.ANALYSIS)
        assert found is not None
        assert not found.available
        assert "VERITAS_REPOSITORY_ROOT" in found.detail

    def test_with_a_root_it_names_where_repositories_come_from(self):
        found = report(root="/srv/repos").get(Capability.ANALYSIS)
        assert found is not None
        assert "/srv/repos" in found.detail


class TestOptionalFeatures:
    def test_remediation_is_off_by_default_and_says_so(self):
        found = report().get(Capability.REMEDIATION)
        assert found is not None
        assert not found.available
        assert "VERITAS_REMEDIATION_ENABLED" in found.detail

    def test_embeddings_off_means_no_claim_can_be_likely_stale(self):
        found = report().get(Capability.EMBEDDINGS)
        assert found is not None
        assert "likely_stale" in found.detail

    def test_revision_comparison_is_reported_rather_than_omitted(self):
        found = report().get(Capability.REVISION_COMPARISON)
        assert found is not None
        assert not found.available
        assert "working tree" in found.detail


class TestTheWireShape:
    def test_it_carries_both_version_numbers(self):
        out = report().to_out()
        assert out.version == "0.1.0"
        assert out.report_schema_version == 1
        assert out.api_version

    def test_it_is_indexable_by_name(self):
        out = report().to_out()
        assert out.by_name()[Capability.HISTORY].available


class TestExtras:
    """A feature switched on without its extra must say so, never crash later."""

    def test_remediation_needs_no_extra_at_all(self, monkeypatch: pytest.MonkeyPatch):
        # Every provider is reached over urllib, so there is no package whose
        # absence could switch this off. What decides it is configuration.
        monkeypatch.setattr(capabilities, "_installed", lambda _: False)
        settings = Settings(remediation_enabled=True, llm_api_key="key")
        found = report(settings).get(Capability.REMEDIATION)
        assert found is not None
        assert found.available

    def test_it_names_the_provider_and_the_model_a_reader_would_check(self):
        settings = Settings(
            remediation_enabled=True, llm_provider="openai", llm_model="gpt-5", llm_api_key="key"
        )
        found = report(settings).get(Capability.REMEDIATION)
        assert found is not None
        assert "openai" in found.detail
        assert "gpt-5" in found.detail

    def test_a_provider_missing_its_credential_cannot_be_configured_at_all(self):
        # So there is no "enabled but misconfigured" capability to report: the
        # state is refused where it is created, not described where it is read.
        with pytest.raises(ConfigurationError):
            Settings(remediation_enabled=True, llm_provider="openai")

    def test_a_keyless_provider_is_available_without_a_credential(self):
        settings = Settings(remediation_enabled=True, llm_provider="ollama")
        found = report(settings).get(Capability.REMEDIATION)
        assert found is not None
        assert found.available

    def test_embeddings_enabled_without_the_extra_is_reported(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(
            capabilities, "_installed", lambda module: module != "sentence_transformers"
        )
        found = report(Settings(embeddings_enabled=True)).get(Capability.EMBEDDINGS)
        assert found is not None
        assert not found.available
        assert "'embeddings' extra" in found.detail

    def test_embeddings_with_the_extra_is_available(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(capabilities, "_installed", lambda _: True)
        found = report(Settings(embeddings_enabled=True)).get(Capability.EMBEDDINGS)
        assert found is not None
        assert found.available

    def test_analysis_without_the_parsing_extra_names_it(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(capabilities, "_installed", lambda module: module != "tree_sitter")
        found = report().get(Capability.ANALYSIS)
        assert found is not None
        assert not found.available
        assert "'parsing' extra" in found.detail

    def test_analysis_is_refused_when_no_engine_could_be_built(self):
        """Reported from what was actually built, not only from what imports."""
        found = describe(
            Settings(),
            InMemoryOutcomeStore(),
            version="0.1.0",
            durable=True,
            analysis_root="/repos",
            engine=False,
        ).get(Capability.ANALYSIS)
        assert found is not None
        assert not found.available

    def test_a_module_that_cannot_be_probed_is_treated_as_absent(self):
        assert not capabilities._installed("not.a real module name")


class TestStoreSelection:
    def test_a_sqlite_url_is_durable(self, tmp_path: Path):
        settings = Settings(database_url=f"sqlite:///{tmp_path / 'veritas.db'}")
        store, durable = store_for(settings)
        assert isinstance(store, SqliteOutcomeStore)
        assert durable

    def test_the_memory_url_keeps_nothing_and_says_so(self):
        store, durable = store_for(Settings(database_url=MEMORY_URL))
        assert isinstance(store, InMemoryOutcomeStore)
        assert not durable

    def test_an_unsupported_url_degrades_rather_than_refusing_to_start(self):
        store, durable = store_for(Settings(database_url="postgresql://localhost/veritas"))
        assert isinstance(store, InMemoryOutcomeStore)
        assert not durable
