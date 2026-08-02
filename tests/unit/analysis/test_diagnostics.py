"""Diagnostics are how the engine says what it could not do."""

from __future__ import annotations

import pytest

from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode
from veritas.core.models import SourceLocation
from veritas.shared.errors import DomainValidationError


def diagnostic(**overrides) -> Diagnostic:
    fields = {
        "code": DiagnosticCode.PARSE_FAILED,
        "message": "File contains a syntax error",
        "location": SourceLocation.at("src/mypkg/client.py", 12),
        "subject": "src/mypkg/client.py",
    }
    return Diagnostic(**{**fields, **overrides})


class TestConstruction:
    def test_requires_a_message(self):
        # A diagnostic a reader cannot act on is the same as no diagnostic.
        with pytest.raises(DomainValidationError):
            diagnostic(message="   ")

    def test_a_location_is_optional(self):
        assert diagnostic(location=None).location is None

    def test_is_immutable(self):
        with pytest.raises(AttributeError):
            diagnostic().message = "other"  # type: ignore[misc]


class TestOrdering:
    def test_sorts_by_file_then_line(self):
        first = diagnostic(location=SourceLocation.at("a.py", 2))
        second = diagnostic(location=SourceLocation.at("b.py", 1))
        assert first.sort_key < second.sort_key

    def test_a_diagnostic_without_a_location_sorts_first(self):
        assert diagnostic(location=None).sort_key < diagnostic().sort_key

    def test_ordering_is_total_for_one_location(self):
        codes = [diagnostic(code=code, subject=code.value).sort_key for code in DiagnosticCode]
        assert len(set(codes)) == len(codes)


class TestRendering:
    def test_reads_as_a_citation(self):
        assert str(diagnostic()) == (
            "src/mypkg/client.py:12 parse_failed: File contains a syntax error"
        )

    def test_omits_the_location_when_there_is_none(self):
        assert str(diagnostic(location=None)) == "parse_failed: File contains a syntax error"
