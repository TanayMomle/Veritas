"""The symbol table is the oracle; these tests pin down what it guarantees."""

from __future__ import annotations

import pytest

from tests.factories import make_parameter, make_signature, make_symbol
from veritas.core.models import (
    Parameter,
    ParameterKind,
    Signature,
    SymbolKind,
    SymbolTable,
)
from veritas.shared.errors import DomainValidationError


class TestParameter:
    def test_required_when_no_default(self):
        assert make_parameter(default=None).is_required

    def test_literal_none_default_is_not_the_same_as_required(self):
        # The distinction that source-text storage exists to preserve.
        assert not make_parameter(default="None").is_required

    def test_variadic_is_never_required(self):
        parameter = make_parameter(name="args", kind=ParameterKind.VAR_POSITIONAL)
        assert not parameter.is_required

    def test_variadic_cannot_have_a_default(self):
        with pytest.raises(DomainValidationError):
            make_parameter(name="args", kind=ParameterKind.VAR_POSITIONAL, default="()")

    def test_name_must_be_an_identifier(self):
        with pytest.raises(DomainValidationError):
            make_parameter(name="not a name")

    def test_position_must_not_be_negative(self):
        with pytest.raises(DomainValidationError):
            make_parameter(position=-1)

    @pytest.mark.parametrize(
        ("annotation", "default", "expected"),
        [
            (None, None, "url"),
            ("str", None, "url: str"),
            (None, "30", "url=30"),
            ("int", "30", "url: int = 30"),
        ],
    )
    def test_render_follows_pep8_spacing(self, annotation, default, expected):
        assert make_parameter(annotation=annotation, default=default).render() == expected

    def test_render_prefixes_variadics(self):
        kwargs = make_parameter(name="kwargs", kind=ParameterKind.VAR_KEYWORD)
        assert kwargs.render() == "**kwargs"


class TestSignature:
    def test_rejects_duplicate_names(self):
        with pytest.raises(DomainValidationError):
            make_signature(make_parameter("a", position=0), make_parameter("a", position=1))

    def test_rejects_non_contiguous_positions(self):
        with pytest.raises(DomainValidationError):
            make_signature(make_parameter("a", position=0), make_parameter("b", position=2))

    def test_rejects_illegal_declaration_order(self):
        with pytest.raises(DomainValidationError):
            make_signature(
                make_parameter("kwargs", ParameterKind.VAR_KEYWORD, position=0),
                make_parameter("url", ParameterKind.POSITIONAL_OR_KEYWORD, position=1),
            )

    def test_rejects_two_var_positional_parameters(self):
        with pytest.raises(DomainValidationError):
            Signature(
                parameters=(
                    Parameter("a", ParameterKind.VAR_POSITIONAL, 0),
                    Parameter("b", ParameterKind.VAR_POSITIONAL, 1),
                )
            )

    def test_required_excludes_defaults_and_variadics(self):
        signature = make_signature(
            make_parameter("url", position=0),
            make_parameter("timeout", position=1, default="30"),
            make_parameter("kwargs", ParameterKind.VAR_KEYWORD, position=2),
        )
        assert signature.names == ("url", "timeout", "kwargs")
        assert [p.name for p in signature.required] == ["url"]

    def test_parameter_lookup(self):
        signature = make_signature(make_parameter("url"))
        assert signature.parameter("url") is not None
        assert signature.parameter("missing") is None

    def test_render_round_trips_a_realistic_signature(self):
        signature = Signature(
            parameters=(
                Parameter("url", ParameterKind.POSITIONAL_OR_KEYWORD, 0, annotation="str"),
                Parameter("timeout", ParameterKind.KEYWORD_ONLY, 1, annotation="int", default="30"),
            ),
            return_annotation="Response",
            is_async=True,
        )
        assert signature.render(name="fetch") == (
            "async fetch(url: str, timeout: int = 30) -> Response"
        )


class TestSymbol:
    def test_name_and_parent_are_derived_from_the_qualified_name(self):
        symbol = make_symbol("mypkg.client.Client.fetch")
        assert symbol.name == "fetch"
        assert symbol.parent == "mypkg.client.Client"

    def test_top_level_symbol_has_no_parent(self):
        assert make_symbol("fetch", kind=SymbolKind.FUNCTION).parent is None

    def test_constant_may_not_carry_a_signature(self):
        with pytest.raises(DomainValidationError):
            make_symbol(kind=SymbolKind.CONSTANT, signature=make_signature())

    def test_rejects_padded_qualified_name(self):
        with pytest.raises(DomainValidationError):
            make_symbol(" mypkg.client ")

    def test_render_prefers_the_signature(self):
        symbol = make_symbol(signature=make_signature(make_parameter("url")))
        assert symbol.render() == "mypkg.client.Client.fetch(url)"

    def test_render_falls_back_to_the_bound_value(self):
        symbol = make_symbol("mypkg.DEFAULT_TIMEOUT", kind=SymbolKind.CONSTANT, value="30")
        assert symbol.render() == "mypkg.DEFAULT_TIMEOUT = 30"

    def test_render_falls_back_to_the_qualified_name(self):
        assert make_symbol("mypkg.client", kind=SymbolKind.MODULE).render() == "mypkg.client"


class TestSymbolTable:
    def test_rejects_duplicate_qualified_names(self):
        with pytest.raises(DomainValidationError):
            SymbolTable.build([make_symbol("a.b"), make_symbol("a.b")])

    def test_build_orders_symbols_deterministically(self):
        table = SymbolTable.build([make_symbol("b.z"), make_symbol("a.y")])
        assert [symbol.qualified_name for symbol in table] == ["a.y", "b.z"]

    def test_exact_lookup(self):
        table = SymbolTable.build([make_symbol("mypkg.client.Client.fetch")])
        assert table.get("mypkg.client.Client.fetch") is not None
        assert table.get("mypkg.client.Client.missing") is None
        assert "mypkg.client.Client.fetch" in table
        assert len(table) == 1

    def test_resolves_a_fully_qualified_reference(self):
        table = SymbolTable.build([make_symbol("mypkg.client.Client.fetch")])
        resolved = table.resolve("mypkg.client.Client.fetch")
        assert [symbol.qualified_name for symbol in resolved] == ["mypkg.client.Client.fetch"]

    def test_an_exact_match_wins_over_a_suffix_match(self):
        # `fetch` is both a module-level function and the suffix of a method.
        # The exact name must not be reported as ambiguous.
        table = SymbolTable.build(
            [make_symbol("fetch", kind=SymbolKind.FUNCTION), make_symbol("mypkg.Client.fetch")]
        )
        assert [symbol.qualified_name for symbol in table.resolve("fetch")] == ["fetch"]

    def test_resolves_a_partial_reference_as_documentation_writes_it(self):
        table = SymbolTable.build([make_symbol("mypkg.client.Client.fetch")])
        assert len(table.resolve("Client.fetch")) == 1
        assert len(table.resolve("fetch")) == 1

    def test_resolves_a_reference_written_as_a_call(self):
        table = SymbolTable.build([make_symbol("mypkg.client.Client.fetch")])
        assert len(table.resolve("`Client.fetch(url)`")) == 1

    def test_reports_ambiguity_instead_of_guessing(self):
        # Two `fetch` methods: a rule that picked one would confidently report a
        # break in the wrong place.
        table = SymbolTable.build(
            [make_symbol("mypkg.client.Client.fetch"), make_symbol("mypkg.admin.Admin.fetch")]
        )
        assert len(table.resolve("fetch")) == 2
        assert len(table.resolve("Client.fetch")) == 1

    def test_unknown_and_unparseable_references_resolve_to_nothing(self):
        table = SymbolTable.build([make_symbol("mypkg.client.Client.fetch")])
        assert table.resolve("nope") == ()
        assert table.resolve("!!!") == ()

    def test_by_kind_and_qualified_names(self):
        table = SymbolTable.build(
            [
                make_symbol("mypkg.fetch", kind=SymbolKind.FUNCTION),
                make_symbol("mypkg.TIMEOUT", kind=SymbolKind.CONSTANT, value="30"),
            ]
        )
        assert [s.qualified_name for s in table.by_kind(SymbolKind.CONSTANT)] == ["mypkg.TIMEOUT"]
        assert table.qualified_names == frozenset({"mypkg.fetch", "mypkg.TIMEOUT"})

    def test_membership_rejects_non_string_keys(self):
        table = SymbolTable.build([make_symbol("mypkg.fetch", kind=SymbolKind.FUNCTION)])
        assert 42 not in table
