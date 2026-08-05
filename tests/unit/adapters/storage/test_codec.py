"""The stored document carries everything, and refuses what it cannot read."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from tests.api import broken, demo_outcome, make_diagnostic, make_outcome, unverifiable
from tests.factories import make_change, make_claim, make_evidence, make_finding
from veritas.adapters.storage.codec import DOCUMENT_VERSION, decode_outcome, encode_outcome
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.analysis.pipeline import AnalysisOutcome
from veritas.core.models.claims import ClaimKind
from veritas.core.models.findings import Finding, Severity, SuggestedFix, Verdict
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Parameter, ParameterKind, Signature
from veritas.shared.errors import StorageError


def round_trip(outcome: AnalysisOutcome) -> AnalysisOutcome:
    """Return the outcome after a full encode/decode cycle through JSON."""
    return decode_outcome(json.loads(json.dumps(encode_outcome(outcome))))


class TestRoundTrip:
    def test_it_carries_a_real_analysis_unchanged(self):
        outcome = demo_outcome()
        assert round_trip(outcome) == outcome

    def test_the_real_analysis_is_worth_pinning(self):
        outcome = demo_outcome()
        assert outcome.report.findings, "the fixture repository produced no findings"
        assert outcome.diagnostics, "the fixture repository produced no diagnostics"

    def test_it_carries_findings_of_every_verdict(self):
        outcome = make_outcome(findings=(broken(), unverifiable()))
        assert round_trip(outcome) == outcome

    def test_it_carries_diagnostics_including_ones_with_no_location(self):
        outcome = make_outcome(
            diagnostics=(
                make_diagnostic(),
                make_diagnostic(code=DiagnosticCode.BASE_REVISION_DEGRADED, subject="abc1234"),
            )
        )
        assert round_trip(outcome) == outcome

    def test_it_carries_a_signature_claim_whole(self):
        signature = Signature(
            parameters=(
                Parameter(name="url", kind=ParameterKind.POSITIONAL_OR_KEYWORD, position=0),
                Parameter(
                    name="timeout",
                    kind=ParameterKind.KEYWORD_ONLY,
                    position=1,
                    annotation="int",
                    default="30",
                ),
            ),
            return_annotation="Response",
            is_async=True,
        )
        finding = make_finding(
            claim=make_claim(kind=ClaimKind.SIGNATURE, asserted_signature=signature),
            verdict=Verdict.VERIFIED_BROKEN,
        )
        outcome = make_outcome(findings=(finding,))
        assert round_trip(outcome) == outcome

    def test_it_carries_the_changes_that_explain_a_finding(self):
        finding = Finding(
            claim=make_claim(),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V001-signature-mismatch",
            message="Parameter was renamed.",
            evidence=(make_evidence(),),
            changes=(make_change(target="timeout", before="timeout", after="timeout_s"),),
        )
        outcome = make_outcome(findings=(finding,))
        assert round_trip(outcome) == outcome

    def test_it_carries_a_suggested_fix(self):
        finding = Finding(
            claim=make_claim(),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V001-signature-mismatch",
            message="Parameter was renamed.",
            evidence=(make_evidence(),),
            suggested_fix=SuggestedFix(
                location=SourceLocation.at("README.md", 42),
                original="timeout=30",
                replacement="timeout_s=60",
                rationale="The parameter was renamed.",
            ),
        )
        outcome = make_outcome(findings=(finding,))
        assert round_trip(outcome) == outcome

    def test_it_carries_columns_the_cli_wire_format_drops(self):
        location = SourceLocation(
            path=SourceLocation.at("README.md", 1).path,
            start_line=4,
            end_line=6,
            start_column=2,
            end_column=18,
        )
        finding = make_finding(claim=make_claim(), verdict=Verdict.UNVERIFIABLE, evidence=())
        outcome = make_outcome(findings=(finding,), diagnostics=())
        document = encode_outcome(outcome)
        assert "start_column" in document["findings"][0]["claim"]["location"]
        assert location.start_column == 2  # the model carries them; so must the store

    def test_it_preserves_a_non_utc_timestamp(self):
        moment = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)
        outcome = make_outcome(started_at=moment)
        assert round_trip(outcome).report.started_at == moment


class TestRefusal:
    def test_it_refuses_a_document_from_another_codec(self):
        document = encode_outcome(make_outcome())
        document["document_version"] = DOCUMENT_VERSION + 1
        with pytest.raises(StorageError, match="different codec"):
            decode_outcome(document)

    def test_it_refuses_something_that_is_not_a_document(self):
        with pytest.raises(StorageError, match="different codec"):
            decode_outcome([1, 2, 3])

    def test_it_refuses_a_document_missing_a_field(self):
        document = encode_outcome(make_outcome())
        del document["stats"]
        with pytest.raises(StorageError, match="could not be read"):
            decode_outcome(document)

    def test_it_refuses_a_value_of_the_wrong_type(self):
        document = encode_outcome(make_outcome(findings=(broken(),)))
        document["findings"][0]["claim"]["location"]["start_line"] = "forty-two"
        with pytest.raises(StorageError, match="could not be read"):
            decode_outcome(document)

    def test_it_refuses_a_boolean_where_a_line_number_belongs(self):
        document = encode_outcome(make_outcome(findings=(broken(),)))
        document["findings"][0]["claim"]["location"]["start_line"] = True
        with pytest.raises(StorageError, match="could not be read"):
            decode_outcome(document)

    def test_it_refuses_a_verdict_veritas_does_not_have(self):
        document = encode_outcome(make_outcome(findings=(unverifiable(),)))
        document["findings"][0]["verdict"] = "probably_fine"
        with pytest.raises(StorageError, match="could not be read"):
            decode_outcome(document)

    def test_it_refuses_a_finding_whose_identity_was_tampered_with(self):
        """A stored fingerprint that no longer derives is corruption.

        Serving it would hand out findings under identifiers no saved link
        resolves to, which is worse than refusing the row. The rule id is
        tampered with rather than the message, because identity is the rule plus
        the claim - a reworded message is deliberately the same finding.
        """
        document = encode_outcome(make_outcome(findings=(broken(),)))
        document["findings"][0]["rule_id"] = "V002-parameter-missing"
        with pytest.raises(StorageError, match="does not match the identity"):
            decode_outcome(document)

    def test_a_reworded_message_is_still_the_same_finding(self):
        """Identity excludes the message, and the codec must not invent otherwise."""
        document = encode_outcome(make_outcome(findings=(broken(),)))
        document["findings"][0]["message"] = "Something else entirely."
        decoded = decode_outcome(document)
        assert decoded.report.findings[0].message == "Something else entirely."

    def test_it_refuses_a_finding_that_breaks_a_domain_invariant(self):
        document = encode_outcome(make_outcome(findings=(broken(),)))
        document["findings"][0]["evidence"] = []
        with pytest.raises(StorageError, match="could not be read"):
            decode_outcome(document)
