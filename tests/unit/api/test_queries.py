"""Search, filter, sort and pagination - the behaviour a reader touches most."""

from __future__ import annotations

import pytest

from tests.api import broken, unverifiable
from tests.factories import make_change, make_claim, make_evidence
from veritas.api.queries import (
    MAX_LIMIT,
    FindingQuery,
    SortDirection,
    SortField,
    apply,
    matches,
    search,
)
from veritas.core.models.findings import Finding, Severity, Verdict


def corpus() -> tuple[Finding, ...]:
    """Return a small set spanning every axis a filter can select on."""
    return (
        broken(rule_id="V001-signature-mismatch", path="README.md", line=42),
        broken(
            rule_id="V005-constant-mismatch",
            subject="demo.client.TIMEOUT",
            path="docs/guide.md",
            line=5,
            severity=Severity.MEDIUM,
            message="demo.client.TIMEOUT is bound to 60, not 30.",
        ),
        unverifiable(rule_id="V000-unverifiable", path="docs/guide.md", line=7),
        unverifiable(
            rule_id="V000-unverifiable",
            subject="demo.client.retry",
            path="src/demo/client.py",
            line=11,
            message="Prose asserts behaviour no AST can answer.",
        ),
    )


class TestFilters:
    def test_no_filter_keeps_everything(self):
        page = apply(corpus(), FindingQuery())
        assert page.total == len(corpus())

    def test_a_verdict_filter_narrows(self):
        page = apply(corpus(), FindingQuery(verdicts=frozenset({Verdict.VERIFIED_BROKEN})))
        assert page.total == 2

    def test_two_verdicts_widen_rather_than_narrow(self):
        query = FindingQuery(verdicts=frozenset({Verdict.VERIFIED_BROKEN, Verdict.UNVERIFIABLE}))
        assert apply(corpus(), query).total == 4

    def test_filters_across_fields_intersect(self):
        query = FindingQuery(
            verdicts=frozenset({Verdict.VERIFIED_BROKEN}),
            severities=frozenset({Severity.MEDIUM}),
        )
        assert apply(corpus(), query).total == 1

    def test_a_rule_filter_narrows(self):
        page = apply(corpus(), FindingQuery(rule_ids=frozenset({"V000-unverifiable"})))
        assert page.total == 2

    def test_a_path_prefix_narrows(self):
        assert apply(corpus(), FindingQuery(path_prefix="docs/")).total == 2

    def test_actionable_only_drops_abstentions(self):
        assert apply(corpus(), FindingQuery(actionable_only=True)).total == 2

    def test_a_filter_matching_nothing_returns_an_empty_page_with_a_total_of_zero(self):
        page = apply(corpus(), FindingQuery(rule_ids=frozenset({"V999-nothing"})))
        assert (page.items, page.total) == ((), 0)

    def test_matches_is_the_predicate_apply_uses(self):
        query = FindingQuery(severities=frozenset({Severity.MEDIUM}))
        expected = [finding for finding in corpus() if matches(finding, query)]
        assert list(apply(corpus(), query).items) == expected


class TestSearch:
    def test_it_finds_the_message(self):
        assert apply(corpus(), FindingQuery(text="bound to 60")).total == 1

    def test_it_is_case_insensitive(self):
        upper = apply(corpus(), FindingQuery(text="TIMEOUT"))
        lower = apply(corpus(), FindingQuery(text="timeout"))
        assert upper.total == lower.total > 0

    def test_it_finds_the_rule_id(self):
        assert apply(corpus(), FindingQuery(text="V005")).total == 1

    def test_it_finds_the_path(self):
        assert apply(corpus(), FindingQuery(text="docs/guide.md")).total == 2

    def test_it_finds_the_documentation_text(self):
        finding = broken(subject="mypkg.thing")
        assert search(finding, "mypkg.thing")

    def test_it_finds_evidence(self):
        finding = broken()
        assert search(finding, "timeout_s=60")

    def test_it_finds_the_change_that_explains_a_finding(self):
        finding = Finding(
            claim=make_claim(),
            verdict=Verdict.VERIFIED_BROKEN,
            severity=Severity.HIGH,
            rule_id="V001-signature-mismatch",
            message="Renamed.",
            evidence=(make_evidence(),),
            changes=(make_change(target="timeout", before="timeout", after="timeout_s"),),
        )
        assert search(finding, "parameter_renamed")

    def test_an_empty_search_matches_everything(self):
        assert search(broken(), "   ")

    def test_a_search_matching_nothing_returns_nothing(self):
        assert apply(corpus(), FindingQuery(text="nonexistent-token")).total == 0

    def test_search_and_a_filter_intersect(self):
        query = FindingQuery(text="guide", verdicts=frozenset({Verdict.UNVERIFIABLE}))
        assert apply(corpus(), query).total == 1


class TestSorting:
    def test_the_default_is_the_report_order(self):
        findings = corpus()
        page = apply(findings, FindingQuery())
        assert list(page.items) == sorted(findings, key=lambda item: item.sort_key)

    def test_descending_reverses_it(self):
        ascending = apply(corpus(), FindingQuery()).items
        descending = apply(corpus(), FindingQuery(direction=SortDirection.DESC)).items
        assert list(descending) == list(reversed(ascending))

    @pytest.mark.parametrize("field", list(SortField))
    def test_every_sort_is_total(self, field: SortField):
        """Two runs of the same sort must produce the same order, always."""
        first = apply(corpus(), FindingQuery(sort=field)).items
        second = apply(tuple(reversed(corpus())), FindingQuery(sort=field)).items
        assert [item.fingerprint for item in first] == [item.fingerprint for item in second]

    def test_sorting_by_path_groups_a_directory(self):
        page = apply(corpus(), FindingQuery(sort=SortField.PATH))
        paths = [str(item.claim.location.path) for item in page.items]
        assert paths == sorted(paths)

    def test_sorting_by_rule_orders_by_identifier(self):
        page = apply(corpus(), FindingQuery(sort=SortField.RULE_ID))
        rules = [item.rule_id for item in page.items]
        assert rules == sorted(rules)

    def test_sorting_by_severity_puts_the_most_severe_first(self):
        page = apply(corpus(), FindingQuery(sort=SortField.SEVERITY))
        assert page.items[0].severity is Severity.HIGH


class TestPagination:
    def test_a_page_reports_the_whole_total(self):
        page = apply(corpus(), FindingQuery(limit=2))
        assert (len(page.items), page.total, page.has_more) == (2, 4, True)

    def test_the_last_page_reports_no_more(self):
        page = apply(corpus(), FindingQuery(limit=2, offset=2))
        assert (len(page.items), page.has_more) == (2, False)

    def test_an_offset_past_the_end_is_empty(self):
        page = apply(corpus(), FindingQuery(offset=99))
        assert (page.items, page.total) == ((), 4)

    def test_paging_covers_every_finding_exactly_once(self):
        seen = [
            item.fingerprint
            for offset in (0, 2)
            for item in apply(corpus(), FindingQuery(limit=2, offset=offset)).items
        ]
        assert len(seen) == len(set(seen)) == 4

    def test_an_oversized_limit_is_clamped_rather_than_refused(self):
        page = apply(corpus(), FindingQuery(limit=5_000))
        assert page.limit == MAX_LIMIT

    def test_a_negative_offset_is_clamped_to_the_start(self):
        assert apply(corpus(), FindingQuery(offset=-5)).offset == 0
