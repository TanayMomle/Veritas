"""``GET /repositories`` and ``GET /statistics`` over HTTP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from tests.api import broken, client, make_diagnostic, make_outcome, populated, unverifiable

START = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)


def at(minute: int, **kwargs):
    """Return an outcome started ``minute`` minutes after the reference instant."""
    return make_outcome(started_at=START + timedelta(minutes=minute), **kwargs)


class TestRepositories:
    def test_an_empty_store_is_an_empty_page(self):
        response = client().get("/api/repositories")
        assert response.status_code == 200
        assert response.json()["total"] == 0

    def test_it_names_each_repository_once(self):
        store = populated(
            at(0, repository="acme/widgets"),
            at(1, repository="acme/widgets"),
            at(2, repository="acme/gadgets"),
        )
        body = client(store).get("/api/repositories").json()
        assert [item["repository"] for item in body["items"]] == [
            "acme/gadgets",
            "acme/widgets",
        ]

    def test_it_counts_the_analyses_and_carries_the_latest(self):
        store = populated(
            at(0, repository="acme/widgets"),
            at(5, repository="acme/widgets", findings=(broken(),)),
        )
        item = client(store).get("/api/repositories").json()["items"][0]
        assert item["analysis_count"] == 2
        assert item["latest"]["broken_count"] == 1

    def test_the_latest_carries_the_coverage_counters(self):
        store = populated(at(0, repository="acme/widgets"))
        item = client(store).get("/api/repositories").json()["items"][0]
        assert item["latest"]["stats"]["symbols_indexed"] == 7


class TestStatistics:
    def test_an_empty_store_is_an_answer_not_a_404(self):
        response = client().get("/api/statistics")
        assert response.status_code == 200
        assert response.json()["analysis_count"] == 0

    def test_a_repository_with_no_analyses_is_an_answer_too(self):
        body = client().get("/api/statistics", params={"repository": "nope"}).json()
        assert (body["repository"], body["analysis_count"]) == ("nope", 0)

    def test_the_totals_are_the_latest_analysis(self):
        store = populated(
            at(0, findings=(broken(), unverifiable())),
            at(5, findings=(broken(),)),
        )
        body = client(store).get("/api/statistics").json()
        assert body["totals"]["by_verdict"]["verified_broken"] == 1
        assert body["totals"]["by_verdict"]["unverifiable"] == 0

    def test_the_trend_spans_history_and_reads_oldest_first(self):
        store = populated(at(0), at(5), at(10))
        trend = client(store).get("/api/statistics").json()["trend"]
        assert len(trend) == 3
        assert [point["started_at"] for point in trend] == sorted(
            point["started_at"] for point in trend
        )

    def test_it_breaks_down_the_latest_analysis_by_rule(self):
        store = populated(
            at(0, findings=(broken(rule_id="V001-signature-mismatch"), unverifiable()))
        )
        body = client(store).get("/api/statistics").json()
        keys = {item["key"]: item["total"] for item in body["by_rule"]}
        assert keys == {"V001-signature-mismatch": 1, "V000-unverifiable": 1}

    def test_it_breaks_down_by_path(self):
        store = populated(at(0, findings=(broken(path="README.md"),)))
        body = client(store).get("/api/statistics").json()
        assert body["by_path"][0]["key"] == "README.md"

    def test_it_reports_why_coverage_was_reduced(self):
        store = populated(at(0, diagnostics=(make_diagnostic(),)))
        body = client(store).get("/api/statistics").json()
        assert body["diagnostic_codes"] == {"parse_failed": 1}

    def test_it_filters_by_repository(self):
        store = populated(
            at(0, repository="acme/widgets", findings=(broken(),)),
            at(1, repository="acme/gadgets"),
        )
        body = client(store).get("/api/statistics", params={"repository": "acme/gadgets"}).json()
        assert body["analysis_count"] == 1
        assert body["totals"]["by_verdict"]["verified_broken"] == 0

    def test_an_oversized_limit_is_refused_by_the_contract(self):
        assert client().get("/api/statistics", params={"limit": 10_000}).status_code == 422
