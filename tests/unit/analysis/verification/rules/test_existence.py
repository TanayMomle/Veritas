"""V006 - absence proves nothing; a recorded departure proves everything."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_symbol
from tests.verification import verification_context
from veritas.analysis.verification.reasons import ReasonCode
from veritas.analysis.verification.rules import SymbolExistenceRule
from veritas.core.models import ChangeKind, Claim, ClaimKind, Verdict

RULE = SymbolExistenceRule()


def claim(subject: str = "mypkg.client.Client.fetch") -> Claim:
    return make_claim(kind=ClaimKind.SYMBOL_EXISTS, subject=subject)


class TestPresent:
    def test_a_declared_symbol_is_consistent_and_cites_its_declaration(self):
        symbol = make_symbol()
        outcome = RULE.evaluate(claim(), verification_context([symbol]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT
        assert outcome.reason.code is ReasonCode.SYMBOL_PRESENT
        assert outcome.evidence[0].location == symbol.location

    def test_a_suffix_reference_resolves_the_way_documentation_writes_it(self):
        outcome = RULE.evaluate(claim("Client.fetch"), verification_context([make_symbol()]))
        assert outcome.verdict is Verdict.VERIFIED_CONSISTENT


class TestDeparture:
    def test_a_removal_recorded_by_the_diff_is_a_break(self):
        gone = make_symbol()
        context = verification_context(
            [],
            base=[gone],
            changes=[
                make_change(
                    kind=ChangeKind.SYMBOL_REMOVED,
                    qualified_name="mypkg.client.Client.fetch",
                )
            ],
        )
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.SYMBOL_REMOVED
        assert outcome.changes[0].kind is ChangeKind.SYMBOL_REMOVED
        assert outcome.evidence[0].location == gone.location

    def test_a_rename_is_a_break_that_names_the_new_symbol(self):
        context = verification_context(
            [make_symbol(qualified_name="mypkg.client.health")],
            base=[make_symbol(qualified_name="mypkg.client.ping")],
            changes=[
                make_change(
                    kind=ChangeKind.SYMBOL_RENAMED,
                    qualified_name="mypkg.client.health",
                    previous_qualified_name="mypkg.client.ping",
                )
            ],
        )
        outcome = RULE.evaluate(claim("mypkg.client.ping"), context)
        assert outcome.verdict is Verdict.VERIFIED_BROKEN
        assert outcome.reason.code is ReasonCode.SYMBOL_RENAMED
        assert "mypkg.client.health" in outcome.reason.message

    def test_a_departure_the_diff_never_recorded_is_not_a_break(self):
        context = verification_context([], base=[make_symbol()])
        outcome = RULE.evaluate(claim(), context)
        assert outcome.verdict is None


class TestAbstention:
    def test_absence_alone_is_never_a_break(self):
        outcome = RULE.evaluate(claim(), verification_context([]))
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.UNRESOLVED_IN_SCOPE

    def test_a_reference_this_repository_never_owned_says_so(self):
        outcome = RULE.evaluate(claim("requests.Session"), verification_context([]))
        assert outcome.reason.code is ReasonCode.UNRESOLVED_UNOWNED
        assert "requests" in outcome.reason.message

    def test_an_inherited_member_is_an_abstention_not_a_deletion(self):
        # ``Widget`` is indexed; its base class is not, so a documented method it
        # inherits resolves to nothing and must not be reported as removed.
        context = verification_context([make_symbol(qualified_name="mypkg.client.Widget")])
        outcome = RULE.evaluate(claim("mypkg.client.Widget.refresh"), context)
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.UNRESOLVED_IN_SCOPE

    def test_an_ambiguous_reference_abstains_and_cites_every_candidate(self):
        context = verification_context(
            [
                make_symbol(qualified_name="mypkg.client.Alpha.send"),
                make_symbol(qualified_name="mypkg.client.Beta.send"),
            ]
        )
        outcome = RULE.evaluate(claim("send"), context)
        assert outcome.verdict is None
        assert outcome.reason.code is ReasonCode.AMBIGUOUS_REFERENCE
        assert len(outcome.evidence) == 2

    def test_a_full_scan_proves_nothing_about_a_missing_symbol(self):
        context = verification_context([make_symbol(qualified_name="mypkg.client.other")])
        assert RULE.evaluate(claim(), context).verdict is None
