"""Values are recognised by parsing them, never by matching a pattern."""

from __future__ import annotations

import pytest

from veritas.analysis.docs.values import MAX_VALUE_LENGTH, normalize_value, parse_type_expression


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("30", "30"),
        ("`30`.", "30"),
        ("**None**", "None"),
        ("True", "True"),
        ("-1", "-1"),
        ('"utf-8"', '"utf-8"'),
        ("'utf-8'", "'utf-8'"),
        ("DEFAULT_TIMEOUT", "DEFAULT_TIMEOUT"),
        ("mypkg.DEFAULT", "mypkg.DEFAULT"),
        ("_DEFAULT", "_DEFAULT"),
        ("()", "()"),
        ("[]", "[]"),
        ("{'a': 1}", "{'a': 1}"),
    ],
)
def test_values_are_returned_as_written(text, expected):
    assert normalize_value(text) == expected


def test_quoting_is_never_rewritten():
    """The symbol table stores source text; a normalised quote is a mismatch."""
    assert normalize_value("'utf-8'") != '"utf-8"'


@pytest.mark.parametrize(
    "text",
    [
        "30 seconds",
        "whatever the server said",
        "",
        "  ",
        "the value of DEFAULT",
        "fetch()",
        "a + b",
        "lambda: 1",
        "none",
        "nothing",
        "true",
    ],
)
def test_prose_that_merely_starts_like_a_value_is_rejected(text):
    assert normalize_value(text) is None


def test_the_literal_constants_are_still_values():
    """`None` is a constant, not a name, so the lower-case rule does not reach it."""
    assert [normalize_value(text) for text in ("None", "True", "False")] == [
        "None",
        "True",
        "False",
    ]


def test_a_value_longer_than_the_ceiling_is_not_a_value():
    assert normalize_value(f'"{"x" * MAX_VALUE_LENGTH}"') is None


@pytest.mark.parametrize(
    "text", ["int", "list[str]", "int | None", "None", "mypkg.Client", "tuple[int, ...]"]
)
def test_type_expressions_are_accepted(text):
    assert parse_type_expression(text) == text


@pytest.mark.parametrize(
    "text", ["the number of rows", "int + str", "", "a bytes object", "def f(): ..."]
)
def test_descriptions_are_not_types(text):
    assert parse_type_expression(text) is None


def test_a_type_longer_than_the_ceiling_is_not_a_type():
    assert parse_type_expression("x" * (MAX_VALUE_LENGTH + 1)) is None


def test_a_syntax_warning_in_a_value_does_not_escape():
    """A README full of regular expressions must not abort an analysis."""
    assert normalize_value('"\\d+"') == '"\\d+"'
