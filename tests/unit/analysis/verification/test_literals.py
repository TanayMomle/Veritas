"""Values and types are compared by what they mean, or not at all."""

from __future__ import annotations

import pytest

from veritas.analysis.verification.literals import (
    MAX_COMPARABLE_CHARS,
    literal_repr,
    simple_type,
    types_agree,
    values_agree,
)


class TestLiteralRepr:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("30", "30"),
            ("0x1E", "30"),
            ("1_000", "1000"),
            ("-1", "-1"),
            ("30.5", "30.5"),
            ("'utf-8'", "'utf-8'"),
            ('"utf-8"', "'utf-8'"),
            ("None", "None"),
            ("True", "True"),
            ("()", "()"),
            ("[1, 2]", "[1, 2]"),
            ("{'a': 1}", "{'a': 1}"),
            ("b'x'", "b'x'"),
            ("  30  ", "30"),
        ],
    )
    def test_literals_render_canonically(self, text, expected):
        assert literal_repr(text) == expected

    @pytest.mark.parametrize(
        "text",
        [
            "DEFAULT_TIMEOUT",
            "settings.timeout",
            "timedelta(seconds=30)",
            "30 seconds",
            "",
            "   ",
            "def",
        ],
    )
    def test_anything_that_names_a_value_is_not_one(self, text):
        assert literal_repr(text) is None

    def test_sets_are_refused_because_their_repr_is_not_stable(self):
        assert literal_repr("{1, 2}") is None
        assert literal_repr("frozenset()") is None
        assert literal_repr("[{1}]") is None
        assert literal_repr("{'a': {1}}") is None

    def test_oversized_text_is_not_a_documented_value(self):
        assert literal_repr("'" + "x" * MAX_COMPARABLE_CHARS + "'") is None

    def test_an_invalid_escape_does_not_escape_as_a_warning(self):
        assert literal_repr(r"'\d+'") == repr("\\d+")


class TestValuesAgree:
    def test_equal_literals_agree_across_spellings(self):
        assert values_agree("30", "0x1E") is True
        assert values_agree("'utf-8'", '"utf-8"') is True

    def test_different_literals_disagree(self):
        assert values_agree("30", "60") is False
        assert values_agree("None", "0") is False

    def test_an_integer_and_the_same_float_are_the_same_default(self):
        assert values_agree("30", "30.0") is True
        assert values_agree("30.0", "30") is True

    def test_a_boolean_is_not_the_number_it_equals(self):
        assert values_agree("True", "1") is False
        assert values_agree("False", "0") is False

    def test_numbers_that_differ_still_differ(self):
        assert values_agree("30", "30.5") is False

    def test_a_named_value_on_either_side_is_not_comparable(self):
        assert values_agree("30", "DEFAULT_TIMEOUT") is None
        assert values_agree("DEFAULT", "30") is None


class TestSimpleType:
    @pytest.mark.parametrize("text", ["int", "bytes", "mypkg.Client", "None", " int "])
    def test_a_name_a_dotted_name_and_none_are_types(self, text):
        assert simple_type(text) == text.strip()

    @pytest.mark.parametrize("text", ["list[str]", "int | None", "30", "'bytes'", "", "not a type"])
    def test_everything_else_is_left_alone(self, text):
        assert simple_type(text) is None

    def test_oversized_text_is_not_a_type(self):
        assert simple_type("A" * (MAX_COMPARABLE_CHARS + 1)) is None


class TestTypesAgree:
    def test_identical_simple_types_agree(self):
        assert types_agree("int", "int") is True

    def test_different_simple_types_disagree(self):
        assert types_agree("str", "bytes") is False

    def test_differing_qualification_is_not_a_contradiction(self):
        assert types_agree("Client", "mypkg.Client") is None
        assert types_agree("mypkg.Client", "Client") is None

    def test_a_subscript_or_union_on_either_side_is_not_comparable(self):
        assert types_agree("list[str]", "Sequence") is None
        assert types_agree("int", "int | None") is None
