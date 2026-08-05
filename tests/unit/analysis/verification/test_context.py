"""Resolution, ownership and the route index a rule is handed."""

from __future__ import annotations

from tests.factories import make_change, make_claim, make_symbol
from tests.verification import verification_context
from veritas.analysis.docs.linker import LinkStatus
from veritas.analysis.verification import VerificationContext
from veritas.core.models import (
    AnalysisContext,
    ChangeKind,
    ClaimSet,
    SymbolKind,
    SymbolTable,
)


class TestResolution:
    def test_one_match_resolves(self):
        symbol = make_symbol()
        context = verification_context([symbol])
        resolution = context.resolve("Client.fetch")
        assert resolution.status is LinkStatus.RESOLVED
        assert resolution.symbol == symbol
        assert resolution.names == ("mypkg.client.Client.fetch",)

    def test_several_matches_are_ambiguous_and_yield_every_candidate(self):
        context = verification_context(
            [
                make_symbol(qualified_name="mypkg.client.Alpha.send"),
                make_symbol(qualified_name="mypkg.client.Beta.send"),
            ]
        )
        resolution = context.resolve("send")
        assert resolution.status is LinkStatus.AMBIGUOUS
        assert resolution.symbol is None
        assert resolution.names == ("mypkg.client.Alpha.send", "mypkg.client.Beta.send")

    def test_no_match_is_unknown(self):
        resolution = verification_context([make_symbol()]).resolve("nothing.here")
        assert resolution.status is LinkStatus.UNKNOWN
        assert resolution.candidates == ()

    def test_base_resolution_without_a_base_revision_is_unknown(self):
        context = verification_context([make_symbol()])
        assert context.resolve_at_base("Client.fetch").status is LinkStatus.UNKNOWN
        assert not context.is_incremental

    def test_base_resolution_reads_the_base_table(self):
        context = verification_context([], base=[make_symbol()])
        assert context.resolve_at_base("Client.fetch").status is LinkStatus.RESOLVED
        assert context.is_incremental


class TestOwnership:
    def test_a_root_is_owned_when_a_module_declares_it(self):
        context = verification_context([make_symbol()])
        assert context.owned_roots == frozenset({"mypkg"})
        assert context.owns("mypkg.anything")
        assert not context.owns("requests.get")

    def test_a_table_with_no_module_owns_nothing(self):
        context = verification_context([make_symbol()], module=None)
        assert context.owned_roots == frozenset()
        assert not context.owns("mypkg.client.Client")

    def test_roots_come_from_both_revisions(self):
        context = verification_context([], base=[make_symbol()], module="mypkg.client")
        assert context.owned_roots == frozenset({"mypkg"})


class TestRouteIndex:
    def test_routes_are_grouped_under_the_handler_that_declares_them(self):
        handler = make_symbol(qualified_name="mypkg.api.create_widget")
        routes = [
            make_symbol(
                qualified_name="mypkg.api.create_widget[POST /v1/widgets]",
                kind=SymbolKind.ROUTE,
                value="POST /v1/widgets",
            ),
            make_symbol(
                qualified_name="mypkg.api.create_widget[GET /v1/widgets]",
                kind=SymbolKind.ROUTE,
                value="GET /v1/widgets",
            ),
        ]
        context = verification_context([handler, *routes])
        found = context.routes_for("mypkg.api.create_widget")
        assert [route.value for route in found] == ["GET /v1/widgets", "POST /v1/widgets"]

    def test_a_handler_with_no_routes_yields_nothing(self):
        assert verification_context([make_symbol()]).routes_for("mypkg.client.Client.fetch") == ()


class TestPassthrough:
    def test_the_frozen_context_is_exposed_unchanged(self):
        claims = ClaimSet.build([make_claim()])
        analysis = AnalysisContext(symbols=SymbolTable.build([make_symbol()]), claims=claims)
        context = VerificationContext.of(analysis)
        assert context.analysis is analysis
        assert context.claims is claims
        assert context.symbols is analysis.symbols
        assert context.base_symbols is None
        assert len(context.changes) == 0

    def test_changes_are_found_under_the_name_documentation_still_uses(self):
        change = make_change(
            kind=ChangeKind.SYMBOL_RENAMED,
            qualified_name="mypkg.client.health",
            previous_qualified_name="mypkg.client.ping",
        )
        context = verification_context([], changes=[change])
        assert context.changes_for("mypkg.client.ping") == (change,)
