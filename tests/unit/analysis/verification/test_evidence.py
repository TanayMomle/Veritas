"""Citations come from the domain objects, not from a rule's prose."""

from __future__ import annotations

import pytest

from tests.factories import make_change, make_parameter, make_signature, make_symbol
from veritas.analysis.verification import evidence
from veritas.analysis.verification.evidence import EVIDENCE_TEMPLATES, EvidenceKind
from veritas.core.models import ChangeKind, SourceLocation


class TestTheTableIsTotal:
    @pytest.mark.parametrize("kind", list(EvidenceKind), ids=lambda kind: kind.value)
    def test_every_kind_has_a_template(self, kind):
        assert EVIDENCE_TEMPLATES[kind].strip()

    def test_no_template_describes_a_kind_that_does_not_exist(self):
        assert set(EVIDENCE_TEMPLATES) == set(EvidenceKind)


class TestDeclaration:
    def test_it_cites_the_line_and_renders_the_symbol(self):
        symbol = make_symbol(
            signature=make_signature(make_parameter(name="url")), line=88
        )
        cited = evidence.declaration(symbol, documented="30", actual="60")
        assert cited.location == SourceLocation.at("src/mypkg/client.py", 88)
        assert cited.summary == "declared as mypkg.client.Client.fetch(url)"
        assert cited.describe().endswith("(documented: 30; actual: 60)")

    def test_a_citation_without_a_comparison_carries_neither_side(self):
        cited = evidence.declaration(make_symbol())
        assert cited.expected is None
        assert cited.actual is None


class TestAbsence:
    def test_it_sends_the_reader_to_where_the_declaration_was(self):
        symbol = make_symbol(line=88)
        cited = evidence.absence(symbol, documented="Client.fetch")
        assert cited.location.start_line == 88
        assert "nowhere at head" in cited.summary
        assert cited.expected == "Client.fetch"
        assert cited.actual is None


class TestFromChange:
    def test_the_wording_is_the_diff_layer_s_own(self):
        change = make_change(target="timeout", before="timeout", after="timeout_s")
        cited = evidence.from_change(change, location=SourceLocation.at("README.md", 1))
        assert cited.summary == change.describe()
        assert cited.expected == "timeout"
        assert cited.actual == "timeout_s"

    def test_a_change_with_no_location_falls_back_to_the_one_supplied(self):
        change = make_change(kind=ChangeKind.BODY_CHANGED)
        placeless = type(change)(
            kind=change.kind, qualified_name=change.qualified_name, location=None
        )
        fallback = SourceLocation.at("src/mypkg/client.py", 5)
        assert evidence.from_change(placeless, location=fallback).location == fallback


class TestCandidate:
    def test_each_candidate_is_a_line_a_reader_can_open(self):
        cited = evidence.candidate(make_symbol(qualified_name="mypkg.client.Alpha.send"))
        assert "mypkg.client.Alpha.send" in cited.summary
        assert cited.location.start_line == 10
