"""The error hierarchy is part of the contract between layers."""

from __future__ import annotations

import pytest

from veritas.shared.errors import (
    AnalysisError,
    ConfigurationError,
    DomainValidationError,
    IntegrationError,
    ParseError,
    PublishError,
    SourceUnavailableError,
    StorageError,
    UnsupportedLanguageError,
    VeritasError,
)

ALL_ERRORS = [
    AnalysisError,
    ConfigurationError,
    DomainValidationError,
    IntegrationError,
    ParseError,
    PublishError,
    SourceUnavailableError,
    StorageError,
    UnsupportedLanguageError,
]


@pytest.mark.parametrize("error_type", ALL_ERRORS)
def test_every_error_is_a_veritas_error(error_type):
    # An exception escaping the pipeline that is not a VeritasError is a bug,
    # not an expected failure. That rule only holds if this does.
    assert issubclass(error_type, VeritasError)


class TestHierarchy:
    @pytest.mark.parametrize("error_type", [ParseError, UnsupportedLanguageError])
    def test_analysis_failures_are_catchable_as_a_group(self, error_type):
        assert issubclass(error_type, AnalysisError)

    @pytest.mark.parametrize("error_type", [SourceUnavailableError, PublishError])
    def test_external_failures_are_catchable_as_a_group(self, error_type):
        assert issubclass(error_type, IntegrationError)

    def test_domain_validation_is_also_a_value_error(self):
        # Lets ordinary `except ValueError` callers keep working.
        assert issubclass(DomainValidationError, ValueError)
        with pytest.raises(ValueError, match="bad"):
            raise DomainValidationError("bad")


class TestContext:
    def test_context_is_rendered_in_the_message(self):
        error = ParseError("Could not parse file", path="src/client.py", line=12)
        assert str(error) == "Could not parse file (line=12, path='src/client.py')"

    def test_a_bare_error_renders_only_its_message(self):
        assert str(VeritasError("something went wrong")) == "something went wrong"

    def test_context_is_available_as_structured_data(self):
        error = ParseError("Could not parse file", path="src/client.py")
        assert error.context["path"] == "src/client.py"
        assert error.message == "Could not parse file"

    def test_context_is_immutable(self):
        error = ParseError("Could not parse file", path="src/client.py")
        with pytest.raises(TypeError):
            error.context["path"] = "elsewhere"  # type: ignore[index]

    def test_repr_is_reconstructive(self):
        error = StorageError("write failed", table="reports")
        assert repr(error) == "StorageError('write failed', context={'table': 'reports'})"
