"""The wire shape carries every field, and re-derives none of them."""

from __future__ import annotations

from tests.api import broken, demo_outcome, make_diagnostic, make_outcome, unverifiable
from tests.factories import make_change, make_claim, make_evidence
from veritas.adapters.storage import InMemoryOutcomeStore
from veritas.analysis.diagnostics import DiagnosticCode
from veritas.analysis.storage import StoredAnalysis
from veritas.api import mapping
from veritas.cli.render.json_report import outcome_json
from veritas.core.models.claims import ClaimKind
from veritas.core.models.findings import Finding, Severity, Verdict
from veritas.core.models.location import SourceLocation
from veritas.core.models.symbols import Parameter, ParameterKind, Signature


def one(outcome=None) -> StoredAnalysis:
    """Return a stored analysis to map from."""
    store = InMemoryOutcomeStore()
    resolved = outcome if outcome is not None else make_outcome(findings=(broken(),))
    analysis_id = store.save(resolved)
    found = store.get(analysis_id)
    assert found is not None
    return found


class TestFindingIdentity:
    def test_an_identifier_names_a_run_and_a_finding(self):
        assert mapping.finding_id("run", "print") == "run:print"

    def test_it_parses_back(self):
        assert mapping.parse_finding_id("run:print") == ("run", "print")

    def test_a_malformed_identifier_is_refused_rather_than_guessed(self):
        for value in ("", "no-separator", ":missing-run", "missing-finding:"):
            assert mapping.parse_finding_id(value) is None

    def test_two_findings_of_one_analysis_have_different_identifiers(self):
        stored = one(make_outcome(findings=(broken(), unverifiable())))
        rows = [mapping.row_out(stored.analysis_id, item) for item in stored.findings]
        assert rows[0].id != rows[1].id

    def test_one_finding_in_two_analyses_has_different_identifiers(self):
        """The fingerprint repeats across runs by design; the identifier must not."""
        finding = broken()
        first = one(make_outcome(findings=(finding,), head_revision="a"))
        second = one(make_outcome(findings=(finding,), head_revision="b"))
        assert first.findings[0].fingerprint == second.findings[0].fingerprint
        assert mapping.finding_id(first.analysis_id, "x") != mapping.finding_id(
            second.analysis_id, "x"
        )


class TestProjection:
    def test_a_location_carries_its_columns_and_its_rendering(self):
        location = SourceLocation(
            path=SourceLocation.at("README.md", 1).path,
            start_line=4,
            end_line=6,
            start_column=2,
            end_column=18,
        )
        out = mapping.location_out(location)
        assert (out.start_column, out.end_column, out.label) == (2, 18, "README.md:4-6")

    def test_a_finding_carries_its_four_fields(self):
        finding = Finding(
            claim=make_claim(),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V001-signature-mismatch",
            message="Parameter timeout was renamed to timeout_s.",
            evidence=(make_evidence(expected="timeout=30", actual="timeout_s=60"),),
            changes=(make_change(target="timeout", before="timeout", after="timeout_s"),),
        )
        out = mapping.finding_out("run", finding)
        assert out.verdict == "verified_broken"
        assert out.claim.raw_text == finding.claim.raw_text
        assert out.evidence[0].expected == "timeout=30"
        assert out.changes[0].describes == finding.changes[0].describe()

    def test_a_signature_claim_carries_every_parameter(self):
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
        )
        finding = Finding(
            claim=make_claim(kind=ClaimKind.SIGNATURE, asserted_signature=signature),
            verdict=Verdict.UNVERIFIABLE,
            severity=Severity.LOW,
            rule_id="V000-unverifiable",
            message="Nothing could answer this.",
        )
        out = mapping.finding_out("run", finding)
        assert out.claim.asserted_signature is not None
        assert [item.name for item in out.claim.asserted_signature.parameters] == [
            "url",
            "timeout",
        ]
        assert out.claim.asserted_signature.rendered == signature.render()

    def test_a_row_flattens_what_a_table_needs(self):
        stored = one()
        row = mapping.row_out(stored.analysis_id, stored.findings[0])
        assert (row.path, row.start_line, row.location_label) == (
            "README.md",
            42,
            "README.md:42",
        )
        assert row.evidence_count == 1

    def test_counts_include_the_zeroes(self):
        stored = one(make_outcome(findings=(broken(),)))
        out = mapping.detail_out(stored)
        assert out.counts.by_verdict["likely_stale"] == 0
        assert set(out.counts.by_severity) == {"critical", "high", "medium", "low"}

    def test_a_detail_never_omits_a_diagnostic(self):
        stored = one(
            make_outcome(
                findings=(broken(),),
                diagnostics=(
                    make_diagnostic(),
                    make_diagnostic(DiagnosticCode.FILE_TOO_LARGE, "Too big to read"),
                ),
            )
        )
        out = mapping.detail_out(stored)
        assert len(out.diagnostics) == out.diagnostic_count == 2

    def test_a_detail_leads_with_the_actionable_findings(self):
        stored = one(make_outcome(findings=(unverifiable(), broken())))
        out = mapping.detail_out(stored)
        assert [item.verdict for item in out.top_findings] == ["verified_broken"]

    def test_a_repository_carries_its_latest_analysis(self):
        store = InMemoryOutcomeStore()
        store.save(make_outcome(findings=(broken(),)))
        out = mapping.repository_out(store.list_repositories()[0])
        assert out.analysis_count == 1
        assert out.latest.broken_count == 1


class TestAgreementWithTheCommandLine:
    """The dashboard and the CLI describe one finding; neither may drop a field.

    They cannot share a serialiser - ``veritas.api`` may not import
    ``veritas.cli`` - so this is the test that keeps the two shapes honest
    instead of a shared module (progress register, debt 23).
    """

    def test_the_row_carries_every_scalar_the_cli_document_does(self):
        outcome = demo_outcome()
        stored = one(outcome)
        document = outcome_json(outcome)
        for cli_finding, finding in zip(document["findings"], stored.findings, strict=True):
            out = mapping.finding_out(stored.analysis_id, finding)
            assert out.rule_id == cli_finding["rule_id"]
            assert out.verdict == cli_finding["verdict"]
            assert out.severity == cli_finding["severity"]
            assert out.message == cli_finding["message"]
            assert out.fingerprint == cli_finding["fingerprint"]
            assert out.is_actionable == cli_finding["is_actionable"]

    def test_the_counts_agree(self):
        outcome = demo_outcome()
        stored = one(outcome)
        document = outcome_json(outcome)
        out = mapping.detail_out(stored)
        assert out.counts.by_verdict == document["counts"]["by_verdict"]
        assert out.counts.by_severity == document["counts"]["by_severity"]

    def test_the_coverage_counters_agree(self):
        outcome = demo_outcome()
        out = mapping.detail_out(one(outcome))
        assert out.stats.model_dump() == outcome_json(outcome)["stats"]
