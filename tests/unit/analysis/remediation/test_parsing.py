"""Everything a model can return that is not an answer, and what happens to it."""

from __future__ import annotations

import pytest

from tests.remediation import ANSWER
from veritas.analysis.remediation.parsing import MAX_COMMIT_SUBJECT, parse_completion


def block(replacement="new text", explanation="because", commit="docs: fix") -> str:
    return (
        f"<replacement>\n{replacement}\n</replacement>\n"
        f"<explanation>\n{explanation}\n</explanation>\n"
        f"<commit>\n{commit}\n</commit>"
    )


class TestAcceptance:
    def test_it_reads_a_well_formed_answer(self):
        parsed = parse_completion(ANSWER)
        assert parsed is not None
        assert parsed.replacement == "    client.fetch(url, timeout_s=60)"
        assert parsed.commit_message == "docs: rename the documented timeout parameter"

    def test_it_keeps_the_replacement_verbatim(self):
        # Indentation and internal blank lines are part of the documentation's
        # markup; collapsing them would produce a patch that reformats.
        parsed = parse_completion(block(replacement="  one\n\n  two"))
        assert parsed is not None
        assert parsed.replacement == "  one\n\n  two"

    def test_it_collapses_the_explanation_to_one_line(self):
        parsed = parse_completion(block(explanation="because\nthe code\nchanged"))
        assert parsed is not None
        assert parsed.explanation == "because the code changed"

    def test_it_ignores_politeness_around_the_blocks(self):
        parsed = parse_completion(f"Sure, here you go.\n\n{block()}\n\nHope that helps!")
        assert parsed is not None

    def test_it_reads_a_replacement_containing_a_code_fence(self):
        # The reason the format is delimiters rather than fences: documentation
        # is full of fences, and a payload that can close its own delimiter is a
        # parser that truncates patches.
        parsed = parse_completion(block(replacement="```python\nfetch()\n```"))
        assert parsed is not None
        assert parsed.replacement == "```python\nfetch()\n```"


class TestRefusal:
    def test_the_refusal_token_yields_nothing(self):
        assert parse_completion("UNABLE") is None

    def test_a_refusal_with_whitespace_around_it_still_counts(self):
        assert parse_completion("  UNABLE\n") is None


class TestRejection:
    @pytest.mark.parametrize("tag", ["replacement", "explanation", "commit"])
    def test_a_missing_block_yields_nothing(self, tag):
        text = block().replace(f"<{tag}>", "").replace(f"</{tag}>", "")
        assert parse_completion(text) is None

    def test_a_repeated_block_yields_nothing(self):
        assert parse_completion(f"{block()}\n{block()}") is None

    @pytest.mark.parametrize("blank", ["", "   ", "\n\n"])
    def test_an_empty_replacement_yields_nothing(self, blank):
        assert parse_completion(block(replacement=blank)) is None

    def test_an_empty_explanation_yields_nothing(self):
        assert parse_completion(block(explanation="   ")) is None

    def test_an_empty_commit_subject_yields_nothing(self):
        assert parse_completion(block(commit="  ")) is None

    def test_an_oversized_commit_subject_yields_nothing(self):
        assert parse_completion(block(commit="x" * (MAX_COMMIT_SUBJECT + 1))) is None

    def test_a_multi_line_commit_subject_is_collapsed_not_rejected(self):
        # A subject with a body under it is the commonest formatting slip and
        # the first line is still usable; a paragraph is caught by the length.
        parsed = parse_completion(block(commit="docs: fix\n\nlonger body"))
        assert parsed is not None
        assert parsed.commit_message == "docs: fix longer body"

    def test_prose_instead_of_an_answer_yields_nothing(self):
        assert parse_completion("I think the documentation is actually correct.") is None

    def test_an_empty_completion_yields_nothing(self):
        assert parse_completion("") is None
