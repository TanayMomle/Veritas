"""Explanations are rendered from a table, never written by a rule."""

from __future__ import annotations

import pytest

from veritas.analysis.verification.reasons import (
    REASON_TEMPLATES,
    REASON_VERDICTS,
    Reason,
    ReasonCode,
)
from veritas.core.models import Verdict
from veritas.shared.errors import DomainValidationError


class TestTheTableIsTotal:
    @pytest.mark.parametrize("code", list(ReasonCode), ids=lambda code: code.value)
    def test_every_code_has_a_template(self, code):
        assert REASON_TEMPLATES[code].strip()

    @pytest.mark.parametrize("code", list(ReasonCode), ids=lambda code: code.value)
    def test_every_code_declares_the_verdict_it_belongs_to(self, code):
        assert code in REASON_VERDICTS

    def test_no_template_or_verdict_describes_a_code_that_does_not_exist(self):
        assert set(REASON_TEMPLATES) == set(ReasonCode)
        assert set(REASON_VERDICTS) == set(ReasonCode)

    def test_a_reason_can_only_reach_a_deterministic_verdict(self):
        reachable = {verdict for verdict in REASON_VERDICTS.values() if verdict is not None}
        assert reachable == {Verdict.VERIFIED_BROKEN, Verdict.VERIFIED_CONSISTENT}

    @pytest.mark.parametrize(
        "code",
        [
            ReasonCode.AMBIGUOUS_REFERENCE,
            ReasonCode.UNRESOLVED_IN_SCOPE,
            ReasonCode.UNRESOLVED_UNOWNED,
            ReasonCode.ABSORBED_BY_VAR_KEYWORD,
            ReasonCode.VALUE_NOT_COMPARABLE,
            ReasonCode.TYPE_NOT_COMPARABLE,
            ReasonCode.NO_RETURN_ANNOTATION,
            ReasonCode.NOT_CALLABLE,
            ReasonCode.NOT_A_ROUTE_HANDLER,
            ReasonCode.POSITIONAL_PLACEHOLDER,
        ],
        ids=lambda code: code.value,
    )
    def test_every_hazard_the_architecture_names_stays_an_abstention(self, code):
        """These are the false positives the design exists to prevent.

        A change that gave any of them a verdict would be the change that makes
        Veritas noisy, so it fails here rather than in a golden diff.
        """
        assert REASON_VERDICTS[code] is None


class TestRendering:
    def test_operands_are_substituted_in_the_order_they_were_observed(self):
        reason = Reason.of(
            ReasonCode.DEFAULT_MISMATCH,
            symbol="mypkg.client.Client.fetch",
            target="timeout",
            documented="30",
            actual="60",
        )
        assert reason.message == (
            "Parameter timeout of mypkg.client.Client.fetch defaults to 60, not 30."
        )
        assert reason.details[0] == ("symbol", "mypkg.client.Client.fetch")

    def test_operands_are_rendered_with_str(self):
        reason = Reason.of(
            ReasonCode.ARITY_EXCEEDED, symbol="f", actual=1, documented=3
        )
        assert "at most 1 positional" in reason.message

    def test_a_brace_in_an_operand_is_inserted_not_formatted(self):
        reason = Reason.of(
            ReasonCode.ROUTE_ABSENT,
            symbol="mypkg.api.delete_widget",
            documented="DELETE /v1/widgets/{id}",
            actual="GET /v1/widgets",
        )
        assert "DELETE /v1/widgets/{id}" in reason.message

    def test_the_verdict_comes_from_the_code(self):
        assert Reason.of(ReasonCode.SYMBOL_PRESENT, subject="a", symbol="b").verdict is (
            Verdict.VERIFIED_CONSISTENT
        )
        assert Reason.of(ReasonCode.NO_RULE, kind="prose").verdict is None


class TestValidation:
    def test_a_missing_operand_is_a_construction_error(self):
        with pytest.raises(DomainValidationError, match="missing operands"):
            Reason.of(ReasonCode.DEFAULT_MISMATCH, symbol="f")

    def test_a_duplicate_operand_is_a_construction_error(self):
        with pytest.raises(DomainValidationError, match="distinct keys"):
            Reason(code=ReasonCode.NO_RULE, details=(("kind", "a"), ("kind", "b")))

    def test_extra_operands_travel_with_the_reason_rather_than_being_dropped(self):
        reason = Reason.of(ReasonCode.NO_RULE, kind="cli_flag", note="nothing extracts one")
        assert ("note", "nothing extracts one") in reason.details
        assert reason.message == "No registered rule can answer a cli_flag claim."
