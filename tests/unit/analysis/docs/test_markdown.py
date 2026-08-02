"""The Markdown block scanner: what it reads, and what it declines to."""

from __future__ import annotations

import pytest

from tests.documents import markdown
from veritas.analysis.docs.markdown import Block, BlockKind, code_spans, scan, table_rows


def blocks(content: str) -> tuple[Block, ...]:
    return scan(markdown(content))


def kinds(content: str) -> list[BlockKind]:
    return [block.kind for block in blocks(content)]


def test_a_heading_carries_its_level_and_text():
    (heading,) = blocks("## The `Client` class")
    assert heading.kind is BlockKind.HEADING
    assert heading.level == 2
    assert heading.lines == ("The `Client` class",)
    assert heading.start_line == 1


def test_closing_hashes_are_not_part_of_a_heading():
    (heading,) = blocks("### Usage ###")
    assert heading.lines == ("Usage",)


@pytest.mark.parametrize("line", ["#hashtag", "####### too deep", "    # indented"])
def test_what_is_not_a_heading(line):
    assert BlockKind.HEADING not in kinds(line)


def test_a_fence_reports_its_language_and_content_lines():
    (block,) = blocks("```python\nx = 1\ny = 2\n```")
    assert block.kind is BlockKind.CODE
    assert block.is_python
    assert block.lines == ("x = 1", "y = 2")
    assert (block.start_line, block.content_start_line, block.end_line) == (1, 2, 4)


def test_an_info_string_is_reduced_to_its_first_word():
    (block,) = blocks("```Python title=example\nx = 1\n```")
    assert block.info == "python"


def test_a_tilde_fence_may_contain_backticks():
    (block,) = blocks("~~~python\nx = `1`\n~~~")
    assert block.lines == ("x = `1`",)


def test_a_longer_run_closes_a_shorter_fence():
    (block,) = blocks("```\ninner\n`````")
    assert block.lines == ("inner",)


def test_a_shorter_run_does_not_close_a_longer_fence():
    (block,) = blocks("````\n```\nstill inside\n````")
    assert block.lines == ("```", "still inside")


def test_an_unterminated_fence_runs_to_the_end_of_the_document():
    """Every renderer does this, and treating the rest as prose would let
    example code be read as documentation."""
    (block,) = blocks("```python\nclient.fetch(url)\nmore text")
    assert block.kind is BlockKind.CODE
    assert block.lines == ("client.fetch(url)", "more text")


def test_a_fence_is_never_scanned_for_inline_spans():
    (block,) = blocks("```python\nx = 1  # `not a span`\n```")
    assert block.spans() == ()


def test_paragraphs_are_split_on_blank_lines():
    assert kinds("one\n\ntwo") == [BlockKind.PARAGRAPH, BlockKind.PARAGRAPH]


def test_a_list_item_is_its_own_block():
    assert kinds("- first\n- second") == [BlockKind.LIST_ITEM, BlockKind.LIST_ITEM]


def test_a_list_item_keeps_its_continuation_lines():
    (item,) = blocks("- first\n  continued")
    assert item.lines == ("- first", "  continued")


@pytest.mark.parametrize("line", ["1. ordered", "1) ordered", "* starred", "+ plus"])
def test_list_markers(line):
    assert kinds(line) == [BlockKind.LIST_ITEM]


@pytest.mark.parametrize("line", ["*emphasis* only", "1.no space", "-not a bullet"])
def test_what_is_not_a_list_item(line):
    assert kinds(line) == [BlockKind.PARAGRAPH]


def test_a_table_needs_a_delimiter_row():
    assert kinds("| a | b |\n| c | d |") == [BlockKind.PARAGRAPH]
    assert kinds("| a | b |\n| --- | --- |\n| c | d |") == [BlockKind.TABLE]


def test_table_rows_drop_the_delimiter_and_trim_the_cells():
    (block,) = blocks("| Name | Default |\n| --- | ---: |\n| `url` |  |")
    rows = table_rows(block)
    assert [row.cells for row in rows] == [("Name", "Default"), ("`url`", "")]
    assert [row.line for row in rows] == [1, 3]


def test_table_rows_of_a_paragraph_are_empty():
    (block,) = blocks("just prose")
    assert table_rows(block) == ()


def test_a_block_quote_is_read_as_the_prose_it_wraps():
    (block,) = blocks("> the default `X` is `1`")
    assert block.kind is BlockKind.PARAGRAPH
    assert block.lines == ("the default `X` is `1`",)


def test_an_indented_block_is_not_recognised_as_code():
    """Deliberate: indistinguishable from list continuation without a full
    parser, and it holds no spans, so no rule fires on it either way."""
    assert kinds("    client.fetch(url)") == [BlockKind.PARAGRAPH]


def test_spans_report_the_document_line_they_sit_on():
    (block,) = blocks("first `a.b` line\nsecond `c.d` line")
    assert [(span.text, span.line) for span in block.spans()] == [("a.b", 1), ("c.d", 2)]


def test_a_backtick_run_closes_only_on_a_run_of_the_same_length():
    assert [span.text for span in code_spans("``a `b` c``", 1)] == ["a `b` c"]


def test_one_space_is_stripped_from_each_end_of_a_span():
    assert [span.text for span in code_spans("` a `", 1)] == ["a"]
    assert [span.text for span in code_spans("`  a  `", 1)] == [" a "]


def test_an_unclosed_backtick_run_is_not_a_span():
    assert code_spans("`unclosed", 1) == ()


def test_an_empty_document_has_no_blocks():
    assert blocks("") == ()
