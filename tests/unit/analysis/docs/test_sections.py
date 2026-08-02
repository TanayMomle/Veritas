"""Docstring sections, in all three conventions that are actually used."""

from __future__ import annotations

import pytest

from tests.documents import docstring
from veritas.analysis.docs.sections import (
    Section,
    SectionKind,
    SectionStyle,
    dedent_lines,
    documented_default,
    parameter_fields,
    return_type,
    sphinx_fields,
    split_sections,
)

GOOGLE = """Fetch a resource.

Args:
    url: The address to fetch.
    timeout (int): Seconds to wait
        before giving up (default: 30).

Returns:
    bytes: The body.

Raises:
    TimeoutError: If nothing answers.
"""

NUMPY = """Summarise rows.

Parameters
----------
rows : list[int]
    The rows.
scale : int
    Multiplier, defaults to 2.

Returns
-------
int
    The total.
"""

SPHINX = """Close the client.

:param bool force: Whether to force it.
:param timeout: Seconds to wait. Defaults to 30.
:type timeout: int
:rtype: None
"""


def sections(text: str) -> tuple[Section, ...]:
    return split_sections(docstring(text))


def section_of(text: str, kind: SectionKind, style: SectionStyle | None = None) -> Section:
    return next(
        item
        for item in sections(text)
        if item.kind is kind and (style is None or item.style is style)
    )


def test_google_sections_are_found_by_their_header():
    found = sections(GOOGLE)
    assert [(item.kind, item.style) for item in found] == [
        (SectionKind.PARAMETERS, SectionStyle.GOOGLE),
        (SectionKind.RETURNS, SectionStyle.GOOGLE),
        (SectionKind.OTHER, SectionStyle.GOOGLE),
    ]


def test_numpy_sections_are_found_by_their_underline():
    found = sections(NUMPY)
    assert [item.style for item in found] == [SectionStyle.NUMPY, SectionStyle.NUMPY]


def test_only_known_titles_open_a_section():
    """Any-word-then-colon would turn every sentence into a parameter block."""
    assert sections("Consider this:\n    indented prose\n") == ()


def test_a_google_section_ends_where_the_indentation_returns():
    section = section_of(GOOGLE, SectionKind.PARAMETERS)
    assert "Returns:" not in section.lines


def test_google_fields_carry_name_type_and_line():
    fields = parameter_fields(section_of(GOOGLE, SectionKind.PARAMETERS))
    assert [item.name for item in fields] == ["url", "timeout"]
    assert fields[1].type_text == "int"
    assert fields[0].line == 4


def test_a_continuation_line_belongs_to_the_field_above_it():
    fields = parameter_fields(section_of(GOOGLE, SectionKind.PARAMETERS))
    assert "before giving up" in fields[1].description


def test_numpy_fields_read_the_type_after_the_colon():
    fields = parameter_fields(section_of(NUMPY, SectionKind.PARAMETERS))
    assert [(item.name, item.type_text) for item in fields] == [
        ("rows", "list[int]"),
        ("scale", "int"),
    ]


def test_numpy_declares_several_names_on_one_line():
    text = "Do it.\n\nParameters\n----------\nrows, scale : int\n    Both of them.\n"
    fields = parameter_fields(section_of(text, SectionKind.PARAMETERS))
    assert [item.name for item in fields] == ["rows", "scale"]
    assert all("Both of them." in item.description for item in fields)


def test_a_stray_word_in_a_numpy_block_is_not_a_parameter():
    """It matches the field grammar; a parameter documented with nothing is not one."""
    text = "Do it.\n\nParameters\n----------\nrows : int\n    How many.\nTODO\n"
    fields = parameter_fields(section_of(text, SectionKind.PARAMETERS))
    assert [item.name for item in fields] == ["rows"]


def test_a_section_that_is_not_a_parameter_block_has_no_fields():
    assert parameter_fields(section_of(GOOGLE, SectionKind.RETURNS)) == ()


@pytest.mark.parametrize(
    ("text", "kind", "expected"),
    [(GOOGLE, SectionKind.RETURNS, "bytes"), (NUMPY, SectionKind.RETURNS, "int")],
)
def test_return_types_are_read_when_they_parse_as_types(text, kind, expected):
    documented = return_type(section_of(text, kind))
    assert documented is not None
    assert documented.type_text == expected


def test_a_returns_block_that_opens_with_a_sentence_documents_no_type():
    text = "Do it.\n\nReturns:\n    The number of rows that were written.\n"
    assert return_type(section_of(text, SectionKind.RETURNS)) is None


def test_return_type_of_another_section_is_nothing():
    assert return_type(section_of(GOOGLE, SectionKind.PARAMETERS)) is None


def test_sphinx_fields_are_read_from_the_whole_docstring():
    fields = sphinx_fields(docstring(SPHINX))
    assert [item.name for item in fields.parameters] == ["force", "timeout"]
    assert fields.parameters[0].type_text == "bool"
    assert fields.returns is not None
    assert fields.returns.type_text == "None"


def test_a_separate_type_field_is_attached_to_its_parameter():
    fields = sphinx_fields(docstring(SPHINX))
    timeout = next(item for item in fields.parameters if item.name == "timeout")
    assert timeout.type_text == "int"


def test_a_docstring_with_no_field_list_asserts_nothing():
    fields = sphinx_fields(docstring("Just prose.\n"))
    assert fields.parameters == ()
    assert fields.returns is None


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Seconds to wait (default: 30).", "30"),
        ("Seconds to wait (default 30)", "30"),
        ("How many. Defaults to 3.", "3"),
        ("Multiplier, defaults to 2.", "2"),
        ("A session, default None", "None"),
        ("Verify certificates (default=True)", "True"),
    ],
)
def test_defaults_are_recognised_then_required_to_parse(description, expected):
    assert documented_default(description) == expected


@pytest.mark.parametrize(
    "description",
    [
        "Defaults to whatever the environment says.",
        "Seconds to wait.",
        "Defaults to the session's own timeout",
        "",
    ],
)
def test_a_marker_without_a_value_claims_nothing(description):
    assert documented_default(description) is None


def test_dedent_keeps_one_line_for_one_line():
    """textwrap.dedent drops a trailing whitespace-only line; line numbers move."""
    lines = ("    first", "", "    second", "    ")
    assert dedent_lines(lines) == ("first", "", "second", "")


def test_dedent_can_hold_the_opening_line_out():
    lines = ("Summary.", "    body", "    ")
    assert dedent_lines(lines, skip_first=True) == ("Summary.", "body", "")


def test_dedent_of_nothing_is_nothing():
    assert dedent_lines(()) == ()
