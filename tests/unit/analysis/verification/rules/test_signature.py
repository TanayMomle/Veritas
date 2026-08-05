"""V001 - keywords assert names, positionals are placeholders, arity is a fact."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_parameter, make_signature, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import SignatureRule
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

RULE = SignatureRule()


def documented(*parameters: Parameter, subject: str = "mypkg.client.Client.fetch") -> Claim:
    return make_claim(
        kind=ClaimKind.SIGNATURE, subject=subject, asserted_signature=make_signature(*parameters)
    )


def written_positional(name: str, position: int) -> Parameter:
    """A bare identifier in a positional slot, as extraction records one."""
    return make_parameter(name=name, position=position)


def written_keyword(name: str, position: int, value: str) -> Parameter:
    """A ``name=value`` fragment, as extraction records one."""
    return make_parameter(
        name=name, kind=ParameterKind.KEYWORD_ONLY, position=position, default=value
    )


def method(
    *parameters: Parameter,
    name: str = "mypkg.client.Client.fetch",
    kind: SymbolKind = SymbolKind.METHOD,
) -> Symbol:
    return make_symbol(qualified_name=name, kind=kind, signature=make_signature(*parameters))


def receiver(name: str = "self") -> Parameter:
    return make_parameter(name=name, position=0)


def declared(
    name: str,
    position: int,
    default: str | None = None,
    kind: ParameterKind = ParameterKind.POSITIONAL_OR_KEYWORD,
) -> Parameter:
    return make_parameter(name=name, kind=kind, position=position, default=default)


class TestAgreement:
    def test_a_bound_call_that_matches_is_consistent(self):
        symbol = method(receiver(), declared("url", 1), declared("timeout", 2, "30"))
        outcome = RULE.evaluate(
            documented(written_positional("url", 0), written_keyword("timeout", 1, "30")),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.SIGNATURE_AGREES

    def test_the_declared_parameter_kind_is_never_compared(self):
        # Extraction records every documented keyword as keyword-only. The
        # declaration says positional-or-keyword, and that is not a mismatch.
        symbol = method(receiver(), declared("timeout", 1, "30"))
        outcome = RULE.evaluate(
            documented(written_keyword("timeout", 0, "30")), verification_context([symbol])
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_an_unbound_spelling_is_compared_unbound(self):
        symbol = method(receiver(), declared("url", 1))
        outcome = RULE.evaluate(
            documented(written_positional("self", 0), written_positional("url", 1)),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT


class TestKeywords:
    def test_an_undeclared_keyword_is_broken(self):
        symbol = method(receiver(), declared("url", 1))
        outcome = RULE.evaluate(
            documented(written_keyword("timeout", 0, "30")), verification_context([symbol])
        )
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.PARAMETER_ABSENT

    def test_a_renamed_keyword_cites_the_rename(self):
        symbol = method(receiver(), declared("url", 1), declared("timeout_s", 2, "60"))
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
        outcome = RULE.evaluate(
            documented(written_positional("url", 0), written_keyword("timeout", 1, "30")), context
        )
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.PARAMETER_RENAMED
        assert outcome.changes[0].after == "timeout_s"

    def test_a_keyword_whose_default_moved_is_broken(self):
        symbol = method(receiver(), declared("timeout", 1, "60"))
        outcome = RULE.evaluate(
            documented(written_keyword("timeout", 0, "30")), verification_context([symbol])
        )
        assert outcome.reason.code is ReasonCode.DEFAULT_MISMATCH

    def test_the_first_contradiction_in_written_order_is_the_finding(self):
        symbol = method(receiver(), declared("timeout", 1, "60"))
        outcome = RULE.evaluate(
            documented(
                written_keyword("missing", 0, "1"), written_keyword("timeout", 1, "30")
            ),
            verification_context([symbol]),
        )
        assert outcome.reason.code is ReasonCode.PARAMETER_ABSENT

    def test_a_keyword_documented_without_a_value_asserts_only_the_name(self):
        """Extraction always records a value; a claim built without one still reads.

        The signature claim is then about which names the interface accepts, and
        nothing is compared against a default that was never documented.
        """
        symbol = method(receiver(), declared("timeout", 1, "60"))
        outcome = RULE.evaluate(
            documented(make_parameter(name="timeout", kind=ParameterKind.KEYWORD_ONLY)),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_var_keyword_absorbs_an_undeclared_keyword(self):
        symbol = method(
            receiver(), make_parameter(name="kw", kind=ParameterKind.VAR_KEYWORD, position=1)
        )
        outcome = RULE.evaluate(
            documented(written_keyword("timeout", 0, "30")), verification_context([symbol])
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.ABSORBED_BY_VAR_KEYWORD


class TestPositionals:
    def test_a_positional_name_that_matches_nothing_is_a_placeholder(self):
        symbol = method(receiver(), declared("url", 1))
        outcome = RULE.evaluate(
            documented(written_positional("address", 0)), verification_context([symbol])
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.POSITIONAL_PLACEHOLDER

    def test_too_many_positionals_is_broken_and_needs_the_receiver_dropped(self):
        symbol = method(receiver(), declared("url", 1))
        outcome = RULE.evaluate(
            documented(written_positional("url", 0), written_positional("extra", 1)),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.ARITY_EXCEEDED
        assert "at most 1" in outcome.reason.message

    def test_var_positional_accepts_any_arity_rather_than_leaving_it_unchecked(self):
        symbol = method(
            receiver(),
            declared("url", 1),
            make_parameter(name="rest", kind=ParameterKind.VAR_POSITIONAL, position=2),
        )
        outcome = RULE.evaluate(
            documented(written_positional("url", 0), written_positional("rest", 1)),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_var_positional_stops_an_overlong_call_being_a_contradiction(self):
        symbol = method(
            receiver(),
            make_parameter(name="items", kind=ParameterKind.VAR_POSITIONAL, position=1),
        )
        outcome = RULE.evaluate(
            documented(written_positional("a", 0), written_positional("b", 1)),
            verification_context([symbol]),
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.POSITIONAL_PLACEHOLDER

    def test_shuffled_positionals_are_broken(self):
        symbol = method(receiver(), declared("url", 1), declared("method", 2))
        outcome = RULE.evaluate(
            documented(written_positional("method", 0), written_positional("url", 1)),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.PARAMETER_REORDERED
        assert outcome.reason.message.endswith("in the order url, method, not method, url.")

    def test_one_matched_positional_says_nothing_about_order(self):
        symbol = method(receiver(), declared("url", 1), declared("method", 2))
        outcome = RULE.evaluate(
            documented(written_positional("url", 0)), verification_context([symbol])
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_an_inserted_parameter_is_not_a_reordering(self):
        symbol = method(receiver(), declared("url", 1), declared("mode", 2), declared("body", 3))
        outcome = RULE.evaluate(
            documented(written_positional("url", 0), written_positional("body", 1)),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT


class TestPartialKnowledge:
    def test_an_unchecked_element_makes_the_whole_claim_unverifiable(self):
        symbol = method(receiver(), declared("url", 1), declared("timeout", 2, "30"))
        outcome = RULE.evaluate(
            documented(written_positional("address", 0), written_keyword("timeout", 1, "30")),
            verification_context([symbol]),
        )
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.POSITIONAL_PLACEHOLDER

    def test_a_contradiction_outranks_an_abstention(self):
        symbol = method(receiver(), declared("url", 1))
        outcome = RULE.evaluate(
            documented(written_positional("address", 0), written_keyword("timeout", 1, "30")),
            verification_context([symbol]),
        )
        assert outcome.verdict is Verdict.VERIFIED_BROKEN


class TestSubject:
    def test_a_class_is_compared_against_its_constructor(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        constructor = method(
            receiver(), declared("base_url", 1), name="mypkg.client.Client.__init__"
        )
        outcome = RULE.evaluate(
            documented(written_positional("base_url", 0), subject="mypkg.client.Client"),
            verification_context([cls, constructor]),
        )
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT

    def test_a_class_with_an_inherited_constructor_abstains(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        outcome = RULE.evaluate(
            documented(written_positional("base_url", 0), subject="mypkg.client.Client"),
            verification_context([cls]),
        )
        assert outcome.reason.code is ReasonCode.NOT_CALLABLE

    def test_a_removed_subject_is_broken_before_any_comparison(self):
        context = verification_context(
            [],
            base=[method(receiver(), declared("url", 1))],
            changes=[
                make_change(
                    kind=ChangeKind.SYMBOL_REMOVED, qualified_name="mypkg.client.Client.fetch"
                )
            ],
        )
        outcome = RULE.evaluate(documented(written_positional("url", 0)), context)
        assert outcome.reason.code is ReasonCode.SYMBOL_REMOVED
