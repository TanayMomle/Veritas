"""The precision corpus. It contains no break, and it must stay that way.

Every construct in ``hazards.md`` and ``hazards.py`` looks verifiable and is not:
a third-party interface, a constant bound to a name, a method name two classes
declare, an inherited member, a parameter absorbed by ``**kwargs``, a variadic
documented with a default, an unannotated return.

This is the analogue of ``near_misses.claims.json`` one stage later, and it fails
for the same reason: the moment a rule is loosened, the file that notices first
is the one that is supposed to be empty of findings.
"""

from __future__ import annotations

from dataclasses import replace

from tests.golden import VERIFICATION_GOLDEN_ROOT, findings_json, read_golden
from tests.regenerate_golden import HAZARD_FINDINGS_SNAPSHOT
from tests.verification import engine, guide_findings, hazards_context, hazards_findings
from veritas.core.models import AnalysisContext, ClaimSet, Verdict


class TestNothingIsProvable:
    def test_the_precision_corpus_contains_no_break(self):
        result = hazards_findings()
        assert result.broken == (), [finding.summarize() for finding in result.broken]

    def test_it_is_not_empty_of_claims_either(self):
        # A corpus that extracted nothing would pass the test above for the
        # wrong reason.
        assert len(hazards_findings()) > 15

    def test_the_findings_match_the_recorded_ones(self):
        recorded = read_golden(HAZARD_FINDINGS_SNAPSHOT, root=VERIFICATION_GOLDEN_ROOT)
        assert findings_json(hazards_findings()) == list(recorded)


class TestEachHazardAbstainsForTheRightReason:
    def messages(self) -> list[str]:
        return [finding.message for finding in hazards_findings().unverifiable]

    def test_a_third_party_interface_is_not_a_deleted_symbol(self):
        assert any("not a package this repository declares" in m for m in self.messages())

    def test_a_constant_bound_to_a_name_is_not_compared_as_text(self):
        assert any("not both literals" in m for m in self.messages())

    def test_an_ambiguous_method_name_is_never_resolved_by_position(self):
        assert any("choosing between them would be a guess" in m for m in self.messages())

    def test_an_inherited_member_is_a_gap_in_our_own_namespace(self):
        assert any("is rooted in hazards" in m for m in self.messages())

    def test_var_keyword_absorbs_an_undeclared_parameter(self):
        assert any("arbitrary keyword arguments" in m for m in self.messages())

    def test_a_variadic_cannot_carry_a_default(self):
        assert any("variadic parameter" in m for m in self.messages())

    def test_an_unannotated_return_contradicts_nothing(self):
        assert any("no return annotation" in m for m in self.messages())


class TestInvariantsAcrossBothCorpora:
    def test_no_prose_claim_is_ever_reported_as_broken(self):
        for result in (guide_findings(), hazards_findings()):
            for finding in result:
                assert finding.claim.is_deterministic or finding.verdict is not (
                    Verdict.VERIFIED_BROKEN
                )

    def test_a_claim_never_receives_a_verdict_and_an_abstention_at_once(self):
        for result in (guide_findings(), hazards_findings()):
            seen: dict[tuple[str, str, str, str], set[Verdict]] = {}
            for finding in result:
                seen.setdefault(finding.claim.identity, set()).add(finding.verdict)
            for key, verdicts in seen.items():
                assert Verdict.UNVERIFIABLE not in verdicts or verdicts == {
                    Verdict.UNVERIFIABLE
                }, key

    def test_extraction_confidence_never_reaches_a_verdict(self):
        """A rule that read ``Claim.confidence`` would break ADR 0001 silently.

        Rewriting every claim's confidence must change nothing, because a
        verdict is a statement about the code and confidence is a statement
        about reading the documentation.
        """
        context = hazards_context()
        rewritten = AnalysisContext(
            symbols=context.symbols,
            claims=ClaimSet.build(
                [replace(claim, confidence=0.75) for claim in context.claims]
            ),
            changes=context.changes,
            base_symbols=context.base_symbols,
        )
        assert [finding.fingerprint for finding in engine().verify(rewritten)] == [
            finding.fingerprint for finding in hazards_findings()
        ]
