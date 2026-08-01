"""Settings must fail loudly at startup rather than silently at analysis time."""

from __future__ import annotations

import pytest

from veritas.shared.config import Settings, load_settings, reset_settings_cache
from veritas.shared.errors import ConfigurationError


@pytest.fixture(autouse=True)
def _clear_cache():
    reset_settings_cache()
    yield
    reset_settings_cache()


class TestDefaults:
    def test_an_empty_environment_yields_a_usable_configuration(self):
        settings = Settings.from_env({})
        assert settings.log_level == "INFO"
        assert settings.log_format == "console"
        assert not settings.embeddings_enabled
        assert not settings.remediation_enabled

    def test_heavyweight_features_are_off_by_default(self):
        # The core install has neither torch nor an LLM client; defaults must
        # not assume otherwise.
        settings = Settings.from_env({})
        assert not settings.embeddings_enabled
        assert not settings.remediation_enabled


class TestParsing:
    @pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", "on"])
    def test_accepts_truthy_spellings(self, raw):
        assert Settings.from_env({"VERITAS_EMBEDDINGS_ENABLED": raw}).embeddings_enabled

    @pytest.mark.parametrize("raw", ["0", "false", "No", "off"])
    def test_accepts_falsy_spellings(self, raw):
        assert not Settings.from_env({"VERITAS_EMBEDDINGS_ENABLED": raw}).embeddings_enabled

    def test_rejects_an_ambiguous_boolean(self):
        with pytest.raises(ConfigurationError, match="boolean"):
            Settings.from_env({"VERITAS_EMBEDDINGS_ENABLED": "maybe"})

    def test_blank_values_fall_back_to_the_default(self):
        assert Settings.from_env({"VERITAS_EMBEDDINGS_ENABLED": "  "}).embeddings_enabled is False

    def test_parses_integers(self):
        settings = Settings.from_env({"VERITAS_ANALYSIS_TIMEOUT_SECONDS": "45"})
        assert settings.analysis_timeout_seconds == 45

    def test_rejects_a_non_integer(self):
        with pytest.raises(ConfigurationError, match="integer"):
            Settings.from_env({"VERITAS_ANALYSIS_TIMEOUT_SECONDS": "soon"})

    def test_enforces_a_minimum(self):
        with pytest.raises(ConfigurationError, match="minimum"):
            Settings.from_env({"VERITAS_MAX_FILE_BYTES": "10"})

    def test_rejects_an_unknown_log_level(self):
        with pytest.raises(ConfigurationError, match="accepted choices"):
            Settings.from_env({"VERITAS_LOG_LEVEL": "CHATTY"})

    def test_rejects_an_unknown_log_format(self):
        with pytest.raises(ConfigurationError, match="accepted choices"):
            Settings.from_env({"VERITAS_LOG_FORMAT": "xml"})

    def test_names_the_offending_variable(self):
        with pytest.raises(ConfigurationError) as caught:
            Settings.from_env({"VERITAS_LOG_LEVEL": "CHATTY"})
        assert caught.value.context["variable"] == "VERITAS_LOG_LEVEL"


class TestCrossFieldRules:
    def test_remediation_requires_an_api_key(self):
        with pytest.raises(ConfigurationError, match="API key"):
            Settings.from_env({"VERITAS_REMEDIATION_ENABLED": "true"})

    def test_remediation_with_a_key_is_accepted(self):
        settings = Settings.from_env(
            {"VERITAS_REMEDIATION_ENABLED": "true", "VERITAS_LLM_API_KEY": "sk-test"}
        )
        assert settings.remediation_enabled


class TestSecretHandling:
    def test_repr_never_leaks_the_api_key(self):
        settings = Settings.from_env({"VERITAS_LLM_API_KEY": "sk-super-secret"})
        assert "sk-super-secret" not in repr(settings)

    def test_describe_redacts_the_api_key(self):
        settings = Settings.from_env({"VERITAS_LLM_API_KEY": "sk-super-secret"})
        described = settings.describe()
        assert described["llm_api_key"] == "***"
        assert described["log_level"] == "INFO"


class TestCaching:
    def test_settings_are_loaded_once(self):
        first = load_settings({"VERITAS_LOG_LEVEL": "DEBUG"})
        second = load_settings({"VERITAS_LOG_LEVEL": "ERROR"})
        assert first is second
        assert second.log_level == "DEBUG"

    def test_reset_allows_reloading(self):
        load_settings({"VERITAS_LOG_LEVEL": "DEBUG"})
        reset_settings_cache()
        assert load_settings({"VERITAS_LOG_LEVEL": "ERROR"}).log_level == "ERROR"
