"""A rule cannot pair the wrong conclusion with the wrong verdict."""

from __future__ import annotations

import pytest

from tests.factories import make_change, make_evidence
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.core.models import Verdict
from veritas.shared.errors import DomainValidationError

BROKEN = Reason.of(ReasonCode.PARAMETER_ABSENT, symbol="f", target="timeout")
CONSISTENT = Reason.of(ReasonCode.PARAMETER_PRESENT, symbol="f", target="timeout")
ABSTAINED = Reason.of(ReasonCode.NO_RULE, kind="prose")


class TestVerdictComesFromTheReason:
    def test_a_contradiction_carries_its_verdict(self):
        outcome = Outcome.broken(BROKEN, evidence=(make_evidence(),))
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.is_decided

    def test_an_agreement_carries_its_verdict(self):
        assert Outcome.consistent(CONSISTENT).verdict is Verdict.VERIFIED_CONSISTENT

    def test_an_abstention_carries_none(self):
        outcome = Outcome.abstained(ABSTAINED)
        assert outcome.verdict is None
        assert not outcome.is_decided


class TestInvariants:
    def test_a_contradiction_must_cite_the_code(self):
        with pytest.raises(DomainValidationError, match="must cite the code"):
            Outcome.broken(BROKEN, evidence=())

    def test_changes_may_only_explain_a_contradiction(self):
        with pytest.raises(DomainValidationError, match="may not ride"):
            Outcome(reason=CONSISTENT, changes=(make_change(),))

    def test_a_contradiction_may_carry_the_change_that_explains_it(self):
        change = make_change()
        outcome = Outcome.broken(BROKEN, evidence=(make_evidence(),), changes=(change,))
        assert outcome.changes == (change,)

    def test_a_contradiction_needs_no_change_on_a_full_scan(self):
        assert Outcome.broken(BROKEN, evidence=(make_evidence(),)).changes == ()

    def test_an_abstention_may_still_cite_what_it_was_torn_between(self):
        assert Outcome.abstained(ABSTAINED, evidence=(make_evidence(),)).evidence


class TestMismatchedConstruction:
    @pytest.mark.parametrize(
        ("builder", "reason"),
        [
            ("broken", CONSISTENT),
            ("broken", ABSTAINED),
            ("consistent", BROKEN),
            ("consistent", ABSTAINED),
            ("abstained", BROKEN),
            ("abstained", CONSISTENT),
        ],
    )
    def test_a_reason_used_for_the_wrong_outcome_is_rejected(self, builder, reason):
        arguments = {"evidence": (make_evidence(),)} if builder == "broken" else {}
        with pytest.raises(DomainValidationError, match="does not belong"):
            getattr(Outcome, builder)(reason, **arguments)
