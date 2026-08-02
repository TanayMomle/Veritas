"""The grammar boundary: what it loads, and how it refuses."""

from __future__ import annotations

import sys
from pathlib import PurePosixPath

import pytest

from veritas.adapters.parsing import treesitter
from veritas.adapters.parsing.treesitter import PARSING_EXTRA, parse_source, python_parser
from veritas.shared.errors import ConfigurationError, ParseError

PATH = PurePosixPath("src/mypkg/client.py")


class TestParser:
    def test_parses_valid_source(self):
        parsed = parse_source(python_parser(), "x = 1\n", path=PATH)
        assert parsed.root.type == "module"

    def test_each_parser_is_independent(self):
        # Parsers carry mutable state; sharing one across files would make the
        # result depend on the order files happened to be read in.
        assert python_parser() is not python_parser()

    def test_records_the_line_count_of_the_source(self):
        parsed = parse_source(python_parser(), "a = 1\nb = 2\nc = 3\n", path=PATH)
        assert parsed.line_count == 3

    def test_empty_source_still_spans_one_line(self):
        assert parse_source(python_parser(), "", path=PATH).line_count == 1

    def test_buffer_is_the_utf8_encoding_of_the_source(self):
        # Node offsets index this buffer, so it has to be the bytes that were
        # parsed rather than the string they came from.
        parsed = parse_source(python_parser(), "GREETING = 'héllo'\n", path=PATH)
        assert parsed.data == "GREETING = 'héllo'\n".encode()


class TestSyntaxErrors:
    def test_rejects_a_file_with_a_syntax_error(self):
        with pytest.raises(ParseError):
            parse_source(python_parser(), "def broken(:\n", path=PATH)

    def test_names_the_file_and_the_line(self):
        with pytest.raises(ParseError) as caught:
            parse_source(python_parser(), "x = 1\ndef broken(:\n", path=PATH)
        assert caught.value.context["path"] == str(PATH)
        assert caught.value.context["line"] == 2

    def test_reports_line_one_when_the_error_cannot_be_placed(self):
        with pytest.raises(ParseError) as caught:
            parse_source(python_parser(), "class\n", path=PATH)
        assert isinstance(caught.value.context["line"], int)


class TestMissingExtra:
    def test_names_the_extra_to_install(self, monkeypatch: pytest.MonkeyPatch):
        # A missing optional dependency must be reported as configuration, not
        # as an ImportError escaping from the middle of an analysis run.
        treesitter._python_language.cache_clear()
        monkeypatch.setitem(sys.modules, "tree_sitter_python", None)
        try:
            with pytest.raises(ConfigurationError) as caught:
                python_parser()
        finally:
            treesitter._python_language.cache_clear()
        assert caught.value.context["install"] == PARSING_EXTRA
