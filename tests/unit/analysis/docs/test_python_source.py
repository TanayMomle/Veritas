"""The ast boundary: strict, total, and never executing anything."""

from __future__ import annotations

import ast

import pytest

from veritas.analysis.docs.python_source import (
    MAX_SNIPPET_CHARS,
    dotted_name,
    parse_expression,
    parse_module,
    segment,
)


def test_valid_python_parses():
    tree = parse_module("x = 1\n")
    assert tree is not None
    assert len(tree.body) == 1


@pytest.mark.parametrize("source", ["def (", "x = = 1", "class:", "for x in:"])
def test_invalid_python_is_declined_rather_than_recovered(source):
    assert parse_module(source) is None


def test_a_null_byte_does_not_escape_as_a_value_error():
    assert parse_module("x = 1\x00") is None


def test_a_snippet_above_the_ceiling_is_not_parsed():
    assert parse_module("x = 1\n" * MAX_SNIPPET_CHARS) is None
    assert parse_expression("1" * (MAX_SNIPPET_CHARS + 1)) is None


def test_a_syntax_warning_is_suppressed_rather_than_raised():
    """Warnings are errors in this project; a README regex must not abort a run."""
    assert parse_module('x = "\\d"') is not None


def test_deep_nesting_fails_as_a_declined_snippet():
    assert parse_module("[" * 500 + "]" * 500) is None


def test_expressions_are_parsed_in_expression_mode():
    parsed = parse_expression("client.fetch")
    assert isinstance(parsed, ast.Attribute)


def test_a_statement_is_not_an_expression():
    assert parse_expression("x = 1") is None


def test_segment_returns_the_text_as_written():
    source = "client.fetch(url,  timeout=30)"
    tree = parse_module(source)
    assert tree is not None
    call = next(node for node in ast.walk(tree) if isinstance(node, ast.Call))
    assert segment(source, call) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [("fetch", "fetch"), ("client.fetch", "client.fetch"), ("a.b.c", "a.b.c")],
)
def test_dotted_names_are_read_off_the_tree(source, expected):
    parsed = parse_expression(source)
    assert parsed is not None
    assert dotted_name(parsed) == expected


@pytest.mark.parametrize("source", ["items[0].fetch", "fetch().close", "(a or b).c", "1 .real"])
def test_a_chain_that_is_not_all_names_has_no_dotted_name(source):
    parsed = parse_expression(source)
    assert parsed is not None
    assert dotted_name(parsed) is None
