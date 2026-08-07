"""The four checks between a completion and a suggestion."""

from __future__ import annotations

from dataclasses import replace

import pytest

from tests.remediation import (
    ANSWER,
    FROZEN_NOW,
    RecordingProvider,
    completion,
    frozen_clock,
    guide_document,
    readme_document,
    removed_constant,
    renamed_parameter,
)
from veritas.analysis.remediation.models import PROMPT_SCHEMA_VERSION
from veritas.analysis.remediation.service import MAX_ADDED_LINES, RemediationService
from veritas.analysis.remediation.templates import PROMPT_VERSION
from veritas.core.models.findings import Verdict
from veritas.shared.errors import DomainValidationError, IntegrationError


def service(provider: RecordingProvider | None = None) -> RemediationService:
    return RemediationService(
        provider=provider if provider is not None else RecordingProvider(),
        clock=frozen_clock,
    )


def answer(replacement: str) -> str:
    return (
        f"<replacement>\n{replacement}\n</replacement>\n"
        "<explanation>\nbecause the signature changed\n</explanation>\n"
        "<commit>\ndocs: correct the call\n</commit>"
    )


class TestDrafting:
    def test_it_returns_the_replacement_the_model_wrote(self):
        drafted = service().draft(renamed_parameter(), guide_document())
        assert drafted is not None
        assert drafted.fix.replacement == "    client.fetch(url, timeout_s=60)"

    def test_the_original_is_the_document_excerpt_not_the_model_output(self):
        # The model is never asked where the edit goes, so it cannot move it.
        drafted = service().draft(renamed_parameter(), guide_document())
        assert drafted is not None
        assert drafted.fix.original == "    client.fetch(url, timeout=30)"
        assert drafted.fix.location == renamed_parameter().claim.location

    def test_it_carries_the_explanation_and_the_commit_subject(self):
        drafted = service().draft(renamed_parameter(), guide_document())
        assert drafted is not None
        assert drafted.explanation.startswith("The parameter was renamed")
        assert drafted.commit_message == "docs: rename the documented timeout parameter"
        assert drafted.fix.rationale == drafted.explanation

    def test_it_names_the_finding_it_answers(self):
        finding = renamed_parameter()
        drafted = service().draft(finding, guide_document())
        assert drafted is not None
        assert drafted.finding_fingerprint == finding.fingerprint


class TestMetadata:
    def test_it_records_the_provider_the_model_and_both_versions(self):
        provider = RecordingProvider(provider_name="ollama", model="llama3.1")
        drafted = service(provider).draft(renamed_parameter(), guide_document())
        assert drafted is not None
        assert drafted.metadata.provider == "ollama"
        assert drafted.metadata.model == "llama3.1"
        assert drafted.metadata.prompt_version == PROMPT_VERSION
        assert drafted.metadata.prompt_schema_version == PROMPT_SCHEMA_VERSION

    def test_it_stamps_the_injected_clock(self):
        drafted = service().draft(renamed_parameter(), guide_document())
        assert drafted is not None
        assert drafted.metadata.generated_at == FROZEN_NOW

    def test_it_records_token_usage_when_the_provider_reports_it(self):
        provider = RecordingProvider(answers=[completion(ANSWER, tokens=(1200, 64))])
        drafted = service(provider).draft(renamed_parameter(), guide_document())
        assert drafted is not None
        assert drafted.metadata.usage.total_tokens == 1264

    def test_it_records_nothing_when_the_provider_reports_nothing(self):
        drafted = service().draft(renamed_parameter(), guide_document())
        assert drafted is not None
        assert drafted.metadata.usage.input_tokens is None


class TestGuards:
    @pytest.mark.parametrize(
        "verdict", [Verdict.LIKELY_STALE, Verdict.UNVERIFIABLE, Verdict.VERIFIED_CONSISTENT]
    )
    def test_an_unproven_finding_never_reaches_the_model(self, verdict):
        provider = RecordingProvider()
        finding = replace(renamed_parameter(), verdict=verdict, evidence=())
        assert service(provider).draft(finding, guide_document()) is None
        assert provider.prompts == []

    def test_an_unparseable_answer_yields_nothing(self):
        provider = RecordingProvider(answers=[completion("I disagree with the finding.")])
        assert service(provider).draft(renamed_parameter(), guide_document()) is None

    def test_a_refusal_yields_nothing(self):
        provider = RecordingProvider(answers=[completion("UNABLE")])
        assert service(provider).draft(renamed_parameter(), guide_document()) is None

    def test_a_replacement_that_changes_nothing_yields_nothing(self):
        provider = RecordingProvider(answers=[completion(answer("client.fetch(url, timeout=30)"))])
        assert service(provider).draft(renamed_parameter(), guide_document()) is None

    def test_a_reflowed_replacement_that_says_the_same_thing_yields_nothing(self):
        provider = RecordingProvider(
            answers=[completion(answer("client.fetch(url,   timeout=30)"))]
        )
        assert service(provider).draft(renamed_parameter(), guide_document()) is None

    def test_a_replacement_that_rewrites_the_page_is_refused(self):
        # The port forbids widening the edit. A model that returned a new
        # section instead of a corrected line has widened it.
        page = "\n".join(f"line {number}" for number in range(MAX_ADDED_LINES + 3))
        provider = RecordingProvider(answers=[completion(answer(page))])
        assert service(provider).draft(renamed_parameter(), guide_document()) is None

    def test_a_replacement_just_inside_the_bound_is_allowed(self):
        page = "\n".join(f"line {number}" for number in range(MAX_ADDED_LINES + 1))
        provider = RecordingProvider(answers=[completion(answer(page))])
        assert service(provider).draft(renamed_parameter(), guide_document()) is not None

    def test_a_document_that_does_not_hold_the_claim_is_a_caller_error(self):
        with pytest.raises(DomainValidationError):
            service().draft(renamed_parameter(), readme_document())


class TestFailure:
    def test_a_provider_failure_propagates_rather_than_being_swallowed(self):
        # Remediation is best-effort: the caller decides that losing a patch
        # degrades a report. Deciding it here would hide an outage.
        provider = RecordingProvider(failure=IntegrationError("the provider is down"))
        with pytest.raises(IntegrationError):
            service(provider).draft(renamed_parameter(), guide_document())


class TestPort:
    def test_generate_is_a_projection_of_draft(self):
        drafted = service().draft(renamed_parameter(), guide_document())
        generated = service().generate(renamed_parameter(), guide_document())
        assert drafted is not None
        assert generated == drafted.fix

    def test_generate_returns_nothing_when_drafting_does(self):
        provider = RecordingProvider(answers=[completion("UNABLE")])
        assert service(provider).generate(renamed_parameter(), guide_document()) is None

    def test_the_generator_names_the_provider_and_the_model(self):
        provider = RecordingProvider(provider_name="openai", model="gpt-5")
        assert service(provider).name == "llm:openai:gpt-5"


class TestStatelessness:
    def test_two_drafts_send_two_independent_prompts(self):
        provider = RecordingProvider()
        remediator = service(provider)
        remediator.draft(renamed_parameter(), guide_document())
        remediator.draft(removed_constant(), readme_document())
        assert len(provider.prompts) == 2
        assert provider.prompts[0].user != provider.prompts[1].user

    def test_a_second_draft_of_one_finding_is_byte_identical(self):
        provider = RecordingProvider()
        remediator = service(provider)
        remediator.draft(renamed_parameter(), guide_document())
        remediator.draft(renamed_parameter(), guide_document())
        assert provider.prompts[0] == provider.prompts[1]
