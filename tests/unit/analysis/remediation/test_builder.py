"""The prompt is a pure function of the finding, and it carries nothing else."""

from __future__ import annotations

from dataclasses import replace

import pytest

from tests.remediation import (
    GUIDE,
    GUIDE_PROMPT_SNAPSHOT,
    README_PROMPT_SNAPSHOT,
    guide_document,
    read_snapshot,
    readme_document,
    removed_constant,
    renamed_parameter,
)
from veritas.analysis.remediation.builder import MAX_CLAIM_LINES, PromptBuilder, eligible
from veritas.analysis.remediation.models import PROMPT_SCHEMA_VERSION, Prompt
from veritas.analysis.remediation.templates import PROMPT_VERSION
from veritas.core.models.claims import Claim, ClaimKind
from veritas.core.models.documents import Document
from veritas.core.models.findings import Finding, Severity, Verdict
from veritas.core.models.location import SourceLocation
from veritas.shared.errors import DomainValidationError


def build(finding: Finding | None = None, document: Document | None = None) -> Prompt:
    return PromptBuilder().build(
        finding if finding is not None else renamed_parameter(),
        document if document is not None else guide_document(),
    )


class TestDeterminism:
    def test_the_same_finding_produces_the_same_bytes(self):
        assert build() == build()

    def test_it_matches_the_recorded_prompt(self):
        assert build().render() == read_snapshot(GUIDE_PROMPT_SNAPSHOT)

    def test_a_finding_with_no_cause_matches_its_own_recording(self):
        prompt = build(removed_constant(), readme_document())
        assert prompt.render() == read_snapshot(README_PROMPT_SNAPSHOT)

    def test_it_stamps_both_versions(self):
        prompt = build()
        assert prompt.version == PROMPT_VERSION
        assert prompt.schema_version == PROMPT_SCHEMA_VERSION


class TestContent:
    def test_it_carries_the_verdict_the_engine_reached(self):
        assert "verdict: verified_broken" in build().user

    def test_it_quotes_the_message_the_reason_table_rendered(self):
        finding = renamed_parameter()
        assert finding.message in build(finding).user

    def test_it_carries_the_evidence_verbatim(self):
        user = build().user
        assert "src/mypkg/client.py:88" in user
        assert "timeout_s=60" in user

    def test_it_names_the_edit_that_caused_the_break(self):
        assert "parameter_renamed" in build().user
        assert "(timeout -> timeout_s)" in build().user

    def test_a_full_scan_finding_omits_the_cause_section_entirely(self):
        # No change evidence exists without a base revision. A heading with
        # nothing under it invites the model to explain the absence.
        prompt = build(removed_constant(), readme_document())
        assert "CAUSE" not in prompt.user

    def test_it_quotes_the_documentation_it_asks_to_be_replaced(self):
        assert "client.fetch(url, timeout=30)" in build().user

    def test_it_shows_the_surrounding_lines_with_file_line_numbers(self):
        user = build().user
        assert "> 5 |     client.fetch(url, timeout=30)" in user
        assert "  3 | Fetching a document is one call." in user

    def test_it_shows_no_more_context_than_it_was_asked_for(self):
        prompt = PromptBuilder(context_lines=0).build(renamed_parameter(), guide_document())
        assert "Fetching a document is one call." not in prompt.user

    def test_it_never_carries_the_repository(self):
        # The model sees the finding's own citations and the document holding
        # the claim. Nothing gives it another file.
        user = build().user
        assert "def fetch" not in user
        assert "import" not in user


class TestRendering:
    def test_a_multi_line_claim_reports_its_span(self):
        document = Document.create("docs/guide.md", GUIDE)
        finding = _at(renamed_parameter(), SourceLocation.span("docs/guide.md", 3, 5))
        assert "lines: 3-5" in build(finding, document).user

    @pytest.mark.parametrize(
        ("before", "after", "expected"),
        [
            ("timeout", "timeout_s", "(timeout -> timeout_s)"),
            (None, "timeout_s", "(-> timeout_s)"),
            ("timeout", None, "(timeout ->)"),
        ],
    )
    def test_a_cause_renders_whichever_side_of_the_edit_exists(self, before, after, expected):
        finding = renamed_parameter()
        change = replace(finding.changes[0], before=before, after=after)
        assert expected in build(replace(finding, changes=(change,))).user

    def test_a_cause_with_neither_side_renders_only_the_kind(self):
        finding = renamed_parameter()
        change = replace(finding.changes[0], before=None, after=None)
        user = build(replace(finding, changes=(change,))).user
        assert "- parameter_renamed: mypkg.client.Client.fetch.timeout\n" in user


class TestEligibility:
    @pytest.mark.parametrize(
        "verdict",
        [Verdict.LIKELY_STALE, Verdict.UNVERIFIABLE, Verdict.VERIFIED_CONSISTENT],
    )
    def test_only_a_proven_break_is_remediable(self, verdict):
        finding = replace(renamed_parameter(), verdict=verdict, evidence=())
        assert not eligible(finding)
        with pytest.raises(DomainValidationError, match="proven"):
            build(finding)

    def test_a_claim_larger_than_the_ceiling_is_refused(self):
        finding = _spanning(MAX_CLAIM_LINES + 1)
        assert not eligible(finding)
        with pytest.raises(DomainValidationError, match="bounded"):
            build(finding, guide_document())

    def test_a_claim_at_the_ceiling_is_allowed(self):
        assert eligible(_spanning(MAX_CLAIM_LINES))


class TestPairing:
    def test_a_document_that_does_not_hold_the_claim_is_a_caller_error(self):
        # Silently drafting against the wrong file is how a patch ends up
        # confidently rewriting a sentence nobody looked at.
        with pytest.raises(DomainValidationError):
            build(renamed_parameter(), readme_document())


def _at(finding: Finding, location: SourceLocation) -> Finding:
    return replace(finding, claim=replace(finding.claim, location=location))


def _spanning(lines: int) -> Finding:
    finding = renamed_parameter()
    location = SourceLocation.span("docs/guide.md", 1, lines)
    claim = Claim(
        kind=ClaimKind.PARAMETER_EXISTS,
        subject="mypkg.client.Client.fetch",
        location=location,
        raw_text="client.fetch(url, timeout=30)",
        target="timeout",
    )
    return Finding(
        claim=claim,
        verdict=Verdict.VERIFIED_BROKEN,
        severity=Severity.HIGH,
        rule_id=finding.rule_id,
        message=finding.message,
        evidence=finding.evidence,
    )
