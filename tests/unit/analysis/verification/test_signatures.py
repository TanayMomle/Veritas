"""Receiver binding: the guard that stops every method mismatching by one."""

from __future__ import annotations

from tests.factories import make_parameter, make_signature, make_symbol
from veritas.analysis.verification.signatures import callable_view
from veritas.core.models import Parameter, ParameterKind, Symbol, SymbolKind, SymbolTable


def method(
    *parameters: Parameter, name: str = "mypkg.client.Client.fetch", returns: str | None = None
) -> Symbol:
    return make_symbol(
        qualified_name=name,
        kind=SymbolKind.METHOD,
        signature=make_signature(*parameters, returns=returns),
    )


def receiver(name: str = "self") -> Parameter:
    return make_parameter(name=name, position=0)


def positional(name: str, position: int, default: str | None = None) -> Parameter:
    return make_parameter(name=name, position=position, default=default)


class TestBinding:
    def test_a_bound_call_does_not_supply_the_receiver(self):
        symbol = method(receiver(), positional("url", 1))
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.bound.names == ("url",)
        assert view.declared.names == ("self", "url")
        assert view.positional_capacity == 1

    def test_cls_is_a_receiver_too(self):
        symbol = method(receiver("cls"), positional("url", 1))
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.bound.names == ("url",)

    def test_documentation_that_spells_the_receiver_keeps_it(self):
        symbol = method(receiver(), positional("url", 1))
        documented = make_signature(receiver(), positional("url", 1))
        view = callable_view(symbol, SymbolTable.build([symbol]), documented=documented)
        assert view is not None
        assert view.bound.names == ("self", "url")
        assert view.positional_capacity == 2

    def test_a_name_lookup_always_sees_the_receiver(self):
        symbol = method(receiver(), positional("url", 1))
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.parameter("self") is not None

    def test_a_function_whose_first_parameter_is_called_self_keeps_it(self):
        symbol = make_symbol(
            qualified_name="mypkg.client.helper",
            kind=SymbolKind.FUNCTION,
            signature=make_signature(receiver(), positional("url", 1)),
        )
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.bound.names == ("self", "url")

    def test_a_static_method_has_no_receiver_to_drop(self):
        symbol = method(positional("url", 0))
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.bound.names == ("url",)

    def test_positions_are_rebased_when_the_receiver_goes(self):
        symbol = method(receiver(), positional("url", 1), positional("timeout", 2, default="30"))
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert [parameter.position for parameter in view.bound.parameters] == [0, 1]


class TestConstructorRedirection:
    def test_a_call_on_a_class_is_compared_against_its_constructor(self):
        constructor = method(
            receiver(), positional("base_url", 1), name="mypkg.client.Client.__init__"
        )
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        view = callable_view(cls, SymbolTable.build([cls, constructor]))
        assert view is not None
        assert view.symbol.qualified_name == "mypkg.client.Client.__init__"
        assert view.bound.names == ("base_url",)

    def test_a_class_declaring_no_constructor_is_not_callable_here(self):
        cls = make_symbol(qualified_name="mypkg.client.Client", kind=SymbolKind.CLASS)
        assert callable_view(cls, SymbolTable.build([cls])) is None

    def test_a_constant_is_not_callable(self):
        symbol = make_symbol(
            qualified_name="mypkg.client.TIMEOUT", kind=SymbolKind.CONSTANT, value="30"
        )
        assert callable_view(symbol, SymbolTable.build([symbol])) is None


class TestVariadics:
    def test_var_keyword_is_reported(self):
        symbol = method(
            receiver(),
            make_parameter(name="options", kind=ParameterKind.VAR_KEYWORD, position=1),
        )
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.accepts_var_keyword
        assert not view.accepts_var_positional

    def test_var_positional_is_reported_and_carries_no_capacity(self):
        symbol = make_symbol(
            qualified_name="mypkg.client.gather",
            kind=SymbolKind.FUNCTION,
            signature=make_signature(
                make_parameter(name="items", kind=ParameterKind.VAR_POSITIONAL, position=0)
            ),
        )
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.accepts_var_positional
        assert view.positional_capacity == 0
        assert view.positional_names == ()

    def test_keyword_only_parameters_are_not_positional_capacity(self):
        symbol = method(
            receiver(),
            positional("url", 1),
            make_parameter(
                name="timeout", kind=ParameterKind.KEYWORD_ONLY, position=2, default="30"
            ),
        )
        view = callable_view(symbol, SymbolTable.build([symbol]))
        assert view is not None
        assert view.positional_names == ("url",)
