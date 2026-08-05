"""Dispatch is declared by a rule, never branched on by the engine."""

from __future__ import annotations

import pytest

from tests.factories import make_claim
from veritas.analysis.verification import DEFAULT_RULES, RuleRegistry
from veritas.analysis.verification.context import VerificationContext
from veritas.analysis.verification.outcomes import Outcome
from veritas.analysis.verification.reasons import Reason, ReasonCode
from veritas.analysis.verification.rules.base import VerificationRule
from veritas.core.models import ChangeKind, Claim, ClaimKind
from veritas.shared.errors import DomainValidationError


class Stub(VerificationRule):
    def __init__(
        self,
        rule_id: str = "V900-stub",
        kinds: frozenset[ClaimKind] = frozenset({ClaimKind.SYMBOL_EXISTS}),
    ) -> None:
        self._rule_id = rule_id
        self._kinds = kinds

    @property
    def rule_id(self) -> str:
        return self._rule_id

    @property
    def description(self) -> str:
        return "a stub"

    @property
    def supported_kinds(self) -> frozenset[ClaimKind]:
        return self._kinds

    def evaluate(self, claim: Claim, context: VerificationContext) -> Outcome:
        del claim, context
        return Outcome.abstained(Reason.of(ReasonCode.NO_RULE, kind="stub"))


class TestValidation:
    def test_a_malformed_rule_id_is_rejected_at_wiring_time(self):
        with pytest.raises(DomainValidationError, match="V<number>"):
            RuleRegistry.of(Stub(rule_id="signature-rule"))

    def test_two_rules_may_not_share_an_id(self):
        with pytest.raises(DomainValidationError, match="share an id"):
            RuleRegistry.of(Stub(), Stub())

    def test_a_rule_answering_nothing_is_rejected(self):
        with pytest.raises(DomainValidationError, match="never be dispatched"):
            RuleRegistry.of(Stub(kinds=frozenset()))


class TestDispatch:
    def test_a_claim_reaches_only_the_rules_that_declared_its_kind(self):
        existence = Stub(rule_id="V900-stub")
        values = Stub(rule_id="V901-stub", kinds=frozenset({ClaimKind.CONSTANT_VALUE}))
        registry = RuleRegistry.of(existence, values)
        assert registry.rules_for(make_claim(kind=ClaimKind.SYMBOL_EXISTS)) == (existence,)
        assert registry.rules_for(
            make_claim(kind=ClaimKind.CONSTANT_VALUE, asserted_value="30")
        ) == (values,)

    def test_an_unanswered_kind_dispatches_to_nothing(self):
        registry = RuleRegistry.of(Stub())
        assert registry.rules_for(make_claim(kind=ClaimKind.PROSE)) == ()

    def test_several_rules_for_one_kind_keep_registration_order(self):
        first = Stub(rule_id="V900-stub")
        second = Stub(rule_id="V901-stub")
        registry = RuleRegistry.of(first, second)
        assert registry.rules_for(make_claim(kind=ClaimKind.SYMBOL_EXISTS)) == (first, second)

    def test_a_rule_that_needs_no_diff_declares_no_changes(self):
        """The default: a rule comparing head state works on a full scan."""
        assert Stub().supported_changes == frozenset()

    def test_a_rule_answering_two_kinds_is_indexed_under_both(self):
        rule = Stub(kinds=frozenset({ClaimKind.SYMBOL_EXISTS, ClaimKind.USAGE_EXAMPLE}))
        registry = RuleRegistry.of(rule)
        assert registry.answered_kinds == {ClaimKind.SYMBOL_EXISTS, ClaimKind.USAGE_EXAMPLE}


class TestTheShippedSet:
    def test_it_registers_without_complaint(self):
        assert len(RuleRegistry.of(*DEFAULT_RULES)) == len(DEFAULT_RULES)

    def test_no_two_shipped_rules_answer_the_same_kind(self):
        registry = RuleRegistry.of(*DEFAULT_RULES)
        for kind in registry.answered_kinds:
            claim_kinds = [rule for rule in registry.rules if kind in rule.supported_kinds]
            assert len(claim_kinds) == 1, f"{kind} is answered by more than one shipped rule"

    def test_every_deterministic_kind_that_is_extracted_has_a_rule(self):
        registry = RuleRegistry.of(*DEFAULT_RULES)
        # CLI_FLAG is deliberately unanswered: nothing extracts one and nothing
        # indexes one, so a rule would be unreachable code.
        expected = set(ClaimKind) - {ClaimKind.PROSE, ClaimKind.CLI_FLAG}
        assert registry.answered_kinds == expected

    def test_every_rule_describes_its_limit(self):
        for rule in DEFAULT_RULES:
            assert rule.description.strip()

    def test_every_declared_change_is_one_the_diff_layer_produces(self):
        for rule in DEFAULT_RULES:
            assert rule.supported_changes <= set(ChangeKind)

    def test_an_empty_registry_is_legal_and_answers_nothing(self):
        assert len(RuleRegistry()) == 0
        assert RuleRegistry().rules_for(make_claim()) == ()
        assert list(RuleRegistry.of(*DEFAULT_RULES)) == list(DEFAULT_RULES)
