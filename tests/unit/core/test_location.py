"""Locations are what make a verdict a citation rather than an opinion."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from veritas.core.models import SourceLocation
from veritas.shared.errors import DomainValidationError


class TestConstruction:
    def test_normalises_windows_separators(self):
        location = SourceLocation.at("src\\mypkg\\client.py", 10)
        assert location.path == PurePosixPath("src/mypkg/client.py")

    def test_normalises_redundant_segments(self):
        assert SourceLocation.at("./src/./client.py", 1).path == PurePosixPath("src/client.py")

    @pytest.mark.parametrize("path", ["/etc/passwd", "../secrets.md", "", "   "])
    def test_rejects_paths_that_escape_the_repository(self, path):
        with pytest.raises(DomainValidationError):
            SourceLocation.at(path, 1)

    def test_rejects_zero_and_negative_lines(self):
        with pytest.raises(DomainValidationError):
            SourceLocation.at("README.md", 0)

    def test_rejects_inverted_spans(self):
        with pytest.raises(DomainValidationError):
            SourceLocation.span("README.md", 10, 5)

    def test_rejects_negative_columns(self):
        with pytest.raises(DomainValidationError):
            SourceLocation(
                path=PurePosixPath("README.md"), start_line=1, end_line=1, start_column=-1
            )


class TestBehaviour:
    def test_line_count_is_inclusive(self):
        assert SourceLocation.span("README.md", 10, 12).line_count == 3
        assert SourceLocation.at("README.md", 10).line_count == 1

    def test_contains_requires_the_same_file(self):
        outer = SourceLocation.span("README.md", 10, 20)
        assert outer.contains(SourceLocation.span("README.md", 12, 15))
        assert not outer.contains(SourceLocation.span("README.md", 12, 25))
        assert not outer.contains(SourceLocation.span("OTHER.md", 12, 15))

    def test_shifted_maps_a_fragment_back_onto_its_file(self):
        # A claim found on line 3 of a docstring that begins at file line 100.
        assert SourceLocation.at("src/client.py", 3).shifted(99).start_line == 102

    def test_shifted_rejects_moving_above_line_one(self):
        with pytest.raises(DomainValidationError):
            SourceLocation.at("src/client.py", 3).shifted(-5)

    def test_equality_and_hashing_ignore_path_spelling(self):
        assert SourceLocation.at("src\\client.py", 3) == SourceLocation.at("src/client.py", 3)
        assert (
            len({SourceLocation.at("src\\client.py", 3), SourceLocation.at("src/client.py", 3)})
            == 1
        )

    def test_str_is_the_clickable_form(self):
        assert str(SourceLocation.at("README.md", 42)) == "README.md:42"
        assert str(SourceLocation.span("README.md", 42, 44)) == "README.md:42-44"

    def test_sort_key_orders_by_file_then_line(self):
        locations = [
            SourceLocation.at("b.md", 1),
            SourceLocation.at("a.md", 9),
            SourceLocation.at("a.md", 2),
        ]
        ordered = sorted(locations, key=lambda item: item.sort_key)
        assert [str(item) for item in ordered] == ["a.md:2", "a.md:9", "b.md:1"]
