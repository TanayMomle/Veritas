"""V002 - a documented parameter name is an assertion, and is checked as one."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_parameter, make_signature, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import ParameterExistsRule
from veritas.core.models import (
    ChangeKind,
    Claim,
    ClaimKind,
    Parameter,
    ParameterKind,
    Symbol,
    SymbolKind,
    Verdict,
)

RULE = ParameterExistsRule()


def claim(target: str = "timeout", subject: str = "mypkg.client.Client.fetch") -> Claim:
    return make_claim(kind=ClaimKind.PARAMETER_EXISTS, subject=subject, target=target)


def method(*parameters: Parameter, name: str = "mypkg.client.Client.fetch") -> Symbol:
    return make_symbol(
        qualified_name=name, kind=SymbolKind.METHOD, signature=make_signature(*parameters)
    )


def receiver() -> Parameter:
    return make_parameter(name="self", position=0)


class TestPresent:
    def test_a_declared_parameter_is_consistent(self):
        symbol = method(receiver(), make_parameter(name="timeout", position=1, default="30"))
        outcome = RULE.evaluate(claim(), verification_context([symbol]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.PARAMETER_PRESENT
        assert outcome.evidence[0].actual == "timeout=30"

    def test_documentation_that_mentions_the_receiver_still_matches(self):
        symbol = method(receiver(), make_parameter(name="url", position=1))
        outcome = RULE.evaluate(claim("self"), verification_context([symbol]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_a_variadic_parameter_counts_as_declared(self):
        symbol = method(
            make_parameter(name="items", kind=ParameterKind.VAR_POSITIONAL, position=0),
            name="mypkg.client.gather",
        )
        outcome = RULE.evaluate(
            claim("items", subject="mypkg.client.gather"), verification_context([symbol])
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_a_parameter_of_a_documented_constructor_is_found(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        constructor = method(
            receiver(),
            make_parameter(name="retries", position=1, default="3"),
            name="mypkg.client.Client.__init__",
        )
        outcome = RULE.evaluate(
            claim("retries", subject="mypkg.client.Client"),
            verification_context([cls, constructor]),
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert "__init__" in outcome.reason.message


class TestAbsent:
    def test_an_undeclared_parameter_is_broken_without_any_diff(self):
        symbol = method(receiver(), make_parameter(name="url", position=1))
        outcome = RULE.evaluate(claim("verify"), verification_context([symbol]))
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.PARAMETER_ABSENT
        assert outcome.changes == ()
        assert outcome.evidence[0].actual == "self, url"

    def test_a_rename_recorded_by_the_diff_becomes_the_explanation(self):
        symbol = method(receiver(), make_parameter(name="timeout_s", position=1, default="60"))
        context = verification_context(
            [symbol],
            changes=[
                make_change(
                    kind=ChangeKind.PARAMETER_RENAMED,
                    target="timeout",
                    before="timeout",
                    after="timeout_s",
                )
            ],
        )
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.PARAMETER_RENAMED
        assert outcome.changes[0].kind is ChangeKind.PARAMETER_RENAMED
        assert len(outcome.evidence) == 2

    def test_a_removal_recorded_by_the_diff_becomes_the_explanation(self):
        symbol = method(receiver(), make_parameter(name="url", position=1))
        context = verification_context(
            [symbol],
            changes=[make_change(kind=ChangeKind.PARAMETER_REMOVED, target="timeout")],
        )
        outcome = RULE.evaluate(claim(), context)
        assert outcome.reason.code is ReasonCode.PARAMETER_REMOVED

    def test_a_callable_with_no_parameters_at_all_still_reads_cleanly(self):
        symbol = method(name="mypkg.client.ping")
        outcome = RULE.evaluate(
            claim("force", subject="mypkg.client.ping"), verification_context([symbol])
        )
        assert outcome.evidence[0].actual == "no parameters"


class TestAbstention:
    def test_var_keyword_makes_absence_unprovable(self):
        symbol = method(
            receiver(),
            make_parameter(name="options", kind=ParameterKind.VAR_KEYWORD, position=1),
        )
        outcome = RULE.evaluate(claim(), verification_context([symbol]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.ABSORBED_BY_VAR_KEYWORD

    def test_var_keyword_outranks_a_recorded_removal(self):
        symbol = method(
            receiver(),
            make_parameter(name="options", kind=ParameterKind.VAR_KEYWORD, position=1),
        )
        context = verification_context(
            [symbol],
            changes=[make_change(kind=ChangeKind.PARAMETER_REMOVED, target="timeout")],
        )
        assert RULE.evaluate(claim(), context).verdict is None

    def test_a_subject_with_no_signature_is_not_a_parameter_question(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        outcome = RULE.evaluate(
            claim("retries", subject="mypkg.client.Client"), verification_context([cls])
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.NOT_CALLABLE

    def test_an_unresolved_subject_never_reaches_the_parameter_check(self):
        outcome = RULE.evaluate(claim(subject="requests.Session.get"), verification_context([]))
        assert outcome.reason.code is ReasonCode.UNRESOLVED_UNOWNED
