"""Signatures are what most documentation claims are checked against."""

from __future__ import annotations

import pytest

from tests.parsing import parse
from veritas.core.models import ParameterKind, Signature
from veritas.shared.errors import ParseError


def signature_of(source: str, name: str = "mypkg.client.f") -> Signature:
    """Return the signature of the symbol ``name`` declared by ``source``."""
    declared = {symbol.qualified_name: symbol for symbol in parse(source)}
    signature = declared[name].signature
    assert signature is not None
    return signature


def kinds(source: str) -> list[tuple[str, ParameterKind]]:
    """Return ``(name, kind)`` for every parameter, in declaration order."""
    return [(item.name, item.kind) for item in signature_of(source).parameters]


class TestParameterKinds:
    def test_plain_parameters_may_be_passed_either_way(self):
        assert kinds("def f(a, b): ...") == [
            ("a", ParameterKind.POSITIONAL_OR_KEYWORD),
            ("b", ParameterKind.POSITIONAL_OR_KEYWORD),
        ]

    def test_slash_makes_everything_before_it_positional_only(self):
        # Read after the parameters it applies to, so it has to be applied
        # backwards. Renaming one of these cannot break a caller, which is the
        # distinction the whole kind system exists for.
        assert kinds("def f(a, b, /, c): ...") == [
            ("a", ParameterKind.POSITIONAL_ONLY),
            ("b", ParameterKind.POSITIONAL_ONLY),
            ("c", ParameterKind.POSITIONAL_OR_KEYWORD),
        ]

    def test_star_makes_everything_after_it_keyword_only(self):
        assert kinds("def f(a, *, b): ...") == [
            ("a", ParameterKind.POSITIONAL_OR_KEYWORD),
            ("b", ParameterKind.KEYWORD_ONLY),
        ]

    def test_bare_star_first_makes_every_parameter_keyword_only(self):
        assert kinds("def f(*, a, b): ...") == [
            ("a", ParameterKind.KEYWORD_ONLY),
            ("b", ParameterKind.KEYWORD_ONLY),
        ]

    def test_var_positional_also_closes_the_positional_list(self):
        assert kinds("def f(a, *args, b): ...") == [
            ("a", ParameterKind.POSITIONAL_OR_KEYWORD),
            ("args", ParameterKind.VAR_POSITIONAL),
            ("b", ParameterKind.KEYWORD_ONLY),
        ]

    def test_recognises_every_kind_in_one_declaration(self):
        assert kinds("def f(a, /, b, *args, c, **kw): ...") == [
            ("a", ParameterKind.POSITIONAL_ONLY),
            ("b", ParameterKind.POSITIONAL_OR_KEYWORD),
            ("args", ParameterKind.VAR_POSITIONAL),
            ("c", ParameterKind.KEYWORD_ONLY),
            ("kw", ParameterKind.VAR_KEYWORD),
        ]

    def test_self_is_a_parameter_like_any_other(self):
        # It is written in the signature. How a documented call binds it is a
        # verification question, not a parsing one.
        parameters = signature_of("class C:\n    def f(self, a): ...", "mypkg.client.C.f")
        assert parameters.names == ("self", "a")


class TestAnnotationsAndDefaults:
    def test_captures_annotations_as_source_text(self):
        parameter = signature_of("def f(a: dict[str, int]): ...").parameters[0]
        assert parameter.annotation == "dict[str, int]"

    def test_captures_defaults_as_written_not_as_evaluated(self):
        # ``timeout=DEFAULT`` and ``timeout=30`` are different claims even when
        # they are the same number.
        parameter = signature_of("def f(timeout=DEFAULT_TIMEOUT): ...").parameters[0]
        assert parameter.default == "DEFAULT_TIMEOUT"

    def test_annotated_default(self):
        parameter = signature_of('def f(mode: str = "r"): ...').parameters[0]
        assert (parameter.annotation, parameter.default) == ("str", '"r"')

    def test_a_literal_none_default_is_not_a_missing_default(self):
        assert signature_of("def f(a=None): ...").parameters[0].default == "None"
        assert not signature_of("def f(a=None): ...").parameters[0].is_required

    def test_annotated_variadics_keep_both_facts(self):
        parameters = signature_of("def f(*args: int, **kw: object): ...").parameters
        assert [(p.name, p.kind, p.annotation) for p in parameters] == [
            ("args", ParameterKind.VAR_POSITIONAL, "int"),
            ("kw", ParameterKind.VAR_KEYWORD, "object"),
        ]

    def test_captures_the_return_annotation(self):
        assert signature_of("def f() -> list[str]: ...").return_annotation == "list[str]"

    def test_no_return_annotation_is_none_not_empty(self):
        assert signature_of("def f(): ...").return_annotation is None

    def test_positions_follow_declaration_order(self):
        positions = [item.position for item in signature_of("def f(a, b, c): ...").parameters]
        assert positions == [0, 1, 2]


class TestAsync:
    def test_async_is_recorded(self):
        assert signature_of("async def f(): ...").is_async

    def test_plain_functions_are_not_async(self):
        assert not signature_of("def f(): ...").is_async


class TestDegenerateDeclarations:
    def test_a_signature_with_no_parameters_is_empty(self):
        assert signature_of("def f(): ...").parameters == ()

    def test_duplicate_parameter_names_fail_the_file(self):
        # Python rejects this too. Indexing half of it would put a signature in
        # the table that no caller could ever match.
        with pytest.raises(ParseError):
            parse("def f(a, a): ...")

    def test_lambdas_are_not_symbols(self):
        declared = {symbol.qualified_name for symbol in parse("handler = lambda x: x")}
        assert "mypkg.client.handler" in declared
        assert not any(name.endswith(".x") for name in declared)
