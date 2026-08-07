"""The metadata a suggestion carries, and the states it refuses to exist in."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tests.remediation import FROZEN_NOW
from veritas.analysis.remediation.models import (
    PROMPT_SCHEMA_VERSION,
    Completion,
    GenerationMetadata,
    Prompt,
    Suggestion,
    TokenUsage,
)
from veritas.core.models.findings import SuggestedFix
from veritas.core.models.location import SourceLocation
from veritas.shared.errors import DomainValidationError


def metadata(**overrides) -> GenerationMetadata:
    values = {
        "provider": "anthropic",
        "model": "claude-sonnet-5",
        "prompt_version": "1",
        "prompt_schema_version": PROMPT_SCHEMA_VERSION,
        "generated_at": FROZEN_NOW,
    }
    return GenerationMetadata(**{**values, **overrides})


def fix() -> SuggestedFix:
    return SuggestedFix(
        location=SourceLocation.at("docs/guide.md", 5),
        original="timeout=30",
        replacement="timeout_s=60",
        rationale="the parameter was renamed",
    )


class TestPrompt:
    def test_it_carries_two_independent_versions(self):
        prompt = Prompt(system="s", user="u", version="3")
        assert prompt.version == "3"
        assert prompt.schema_version == PROMPT_SCHEMA_VERSION

    @pytest.mark.parametrize("field_name", ["system", "user", "version"])
    def test_it_refuses_an_empty_part(self, field_name):
        values = {"system": "s", "user": "u", "version": "1", field_name: "  "}
        with pytest.raises(DomainValidationError):
            Prompt(**values)

    def test_it_has_no_channel_for_conversation_history(self):
        # Statelessness is structural: there is no message list to append to.
        assert not hasattr(Prompt(system="s", user="u", version="1"), "messages")


class TestTokenUsage:
    def test_unreported_usage_is_none_rather_than_zero(self):
        assert Completion(text="hi").usage.total_tokens is None

    def test_it_sums_only_when_both_sides_are_known(self):
        assert TokenUsage(input_tokens=10, output_tokens=5).total_tokens == 15
        assert TokenUsage(input_tokens=10).total_tokens is None

    def test_it_refuses_a_negative_count(self):
        with pytest.raises(DomainValidationError):
            TokenUsage(input_tokens=-1)


class TestGenerationMetadata:
    def test_it_records_who_drafted_and_against_which_template(self):
        recorded = metadata()
        assert recorded.provider == "anthropic"
        assert recorded.model == "claude-sonnet-5"
        assert recorded.prompt_version == "1"
        assert recorded.prompt_schema_version == PROMPT_SCHEMA_VERSION

    def test_it_refuses_a_naive_timestamp(self):
        with pytest.raises(DomainValidationError, match="timezone"):
            metadata(generated_at=datetime(2026, 8, 7, 12, 0, 0))  # noqa: DTZ001

    def test_it_accepts_any_timezone_aware_instant(self):
        assert metadata(generated_at=datetime.now(UTC)).generated_at.tzinfo is not None

    @pytest.mark.parametrize(
        "field_name", ["provider", "model", "prompt_version", "prompt_schema_version"]
    )
    def test_it_refuses_an_incomplete_record(self, field_name):
        with pytest.raises(DomainValidationError):
            metadata(**{field_name: " "})


class TestSuggestion:
    def test_it_names_the_finding_it_answers(self):
        suggestion = Suggestion(
            finding_fingerprint="abc123",
            fix=fix(),
            explanation="the parameter was renamed",
            commit_message="docs: rename the parameter",
            metadata=metadata(),
        )
        assert suggestion.finding_fingerprint == "abc123"

    @pytest.mark.parametrize(
        ("field_name", "value"),
        [
            ("finding_fingerprint", " "),
            ("explanation", " "),
            ("commit_message", " "),
            ("commit_message", "docs: fix\nand a body"),
        ],
    )
    def test_it_refuses_to_exist_incomplete(self, field_name, value):
        values = {
            "finding_fingerprint": "abc123",
            "fix": fix(),
            "explanation": "why",
            "commit_message": "docs: fix",
            "metadata": metadata(),
            field_name: value,
        }
        with pytest.raises(DomainValidationError):
            Suggestion(**values)
