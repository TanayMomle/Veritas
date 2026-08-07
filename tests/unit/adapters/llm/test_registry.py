"""Configuration in, provider out - and the two lists that must not drift."""

from __future__ import annotations

import pytest

from tests.remediation import settings_for
from veritas.adapters.llm.base import HttpProvider
from veritas.adapters.llm.registry import PROVIDERS, build_llm_provider
from veritas.analysis.remediation.provider import ProviderIdentity, ProviderName
from veritas.shared.config import KEYLESS_LLM_PROVIDERS, LLM_PROVIDERS
from veritas.shared.errors import ConfigurationError, DomainValidationError


class TestCoverage:
    def test_settings_and_the_enum_name_the_same_providers(self):
        # The shared kernel may not import the analysis layer, so the two lists
        # are kept in step here rather than by an import. A name in one and not
        # the other is a setting that loads and fails at the first completion.
        assert {provider.value for provider in ProviderName} == LLM_PROVIDERS

    def test_every_name_has_an_adapter(self):
        assert set(PROVIDERS) == set(ProviderName)

    @pytest.mark.parametrize("name", sorted(LLM_PROVIDERS))
    def test_each_provider_can_be_built(self, name):
        built = build_llm_provider(settings_for(provider=name, model="a-model"))
        assert built.identity.name == name
        assert built.identity.model == "a-model"


class TestConfiguration:
    def test_the_default_base_url_is_the_providers_own(self):
        built = build_llm_provider(settings_for(provider="openai"))
        assert isinstance(built, HttpProvider)
        assert built.base_url == "https://api.openai.com/v1"

    def test_a_configured_base_url_wins_and_loses_its_trailing_slash(self):
        built = build_llm_provider(settings_for(base_url="https://gateway.internal/v1/"))
        assert isinstance(built, HttpProvider)
        assert built.base_url == "https://gateway.internal/v1"

    def test_a_keyless_provider_needs_no_credential(self):
        built = build_llm_provider(settings_for(provider="ollama", api_key=None))
        assert built.identity.name == "ollama"

    def test_a_provider_that_needs_a_key_and_has_none_is_a_configuration_error(self):
        settings = settings_for(enabled=False, api_key=None)
        with pytest.raises(ConfigurationError, match="needs an API key"):
            build_llm_provider(settings)

    def test_a_name_with_no_adapter_is_a_configuration_error_not_a_value_error(self):
        # Unreachable through the environment loader, which validates the name.
        # The state is forced here because an adapter boundary that let a raw
        # ValueError escape would violate the error contract in
        # veritas.shared.errors, and the guard is worth having.
        settings = settings_for()
        object.__setattr__(settings, "llm_provider", "a-provider-nobody-wrote")
        with pytest.raises(ConfigurationError, match="No adapter exists"):
            build_llm_provider(settings)

    def test_keyless_providers_are_a_subset_of_the_known_ones(self):
        assert KEYLESS_LLM_PROVIDERS <= LLM_PROVIDERS


class TestIdentity:
    @pytest.mark.parametrize(("name", "model"), [(" ", "m"), ("openai", " ")])
    def test_an_incomplete_identity_cannot_exist(self, name, model):
        # It is recorded on every suggestion; a blank half would be a
        # provenance record nobody could act on.
        with pytest.raises(DomainValidationError):
            ProviderIdentity(name=name, model=model)
