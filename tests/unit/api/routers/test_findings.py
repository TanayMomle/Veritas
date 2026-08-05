"""``GET /findings`` and ``GET /finding/{id}`` over HTTP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from tests.api import broken, client, make_outcome, unverifiable
from veritas.adapters.storage import InMemoryOutcomeStore
from veritas.api.mapping import finding_id

START = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)


def stocked() -> tuple[InMemoryOutcomeStore, str]:
    """Return a store holding one analysis, and its identifier."""
    store = InMemoryOutcomeStore()
    analysis_id = store.save(
        make_outcome(
            started_at=START,
            findings=(
                broken(rule_id="V001-signature-mismatch", path="README.md", line=42),
                broken(
                    rule_id="V005-constant-mismatch",
                    subject="demo.client.TIMEOUT",
                    path="docs/guide.md",
                    line=5,
                    message="demo.client.TIMEOUT is bound to 60, not 30.",
                ),
                unverifiable(path="docs/guide.md", line=7),
            ),
        )
    )
    return store, analysis_id


class TestSelectingAnAnalysis:
    def test_an_analysis_id_selects_it(self):
        store, analysis_id = stocked()
        body = client(store).get("/api/findings", params={"analysis_id": analysis_id}).json()
        assert body["total"] == 3

    def test_a_repository_selects_its_most_recent_analysis(self):
        store, _ = stocked()
        newest = store.save(
            make_outcome(started_at=START + timedelta(minutes=1), findings=(broken(),))
        )
        body = client(store).get("/api/findings", params={"repository": "acme/widgets"}).json()
        assert body["total"] == 1
        assert body["items"][0]["analysis_id"] == newest

    def test_an_analysis_id_wins_over_a_repository(self):
        store, analysis_id = stocked()
        store.save(make_outcome(started_at=START + timedelta(minutes=1), findings=(broken(),)))
        body = (
            client(store)
            .get(
                "/api/findings",
                params={"analysis_id": analysis_id, "repository": "acme/widgets"},
            )
            .json()
        )
        assert body["total"] == 3

    def test_no_selector_is_refused_rather_than_answered_arbitrarily(self):
        store, _ = stocked()
        response = client(store).get("/api/findings")
        assert response.status_code == 404

    def test_an_unknown_analysis_is_a_404(self):
        assert client().get("/api/findings", params={"analysis_id": "nope"}).status_code == 404

    def test_a_repository_with_no_analyses_is_a_404(self):
        assert client().get("/api/findings", params={"repository": "nope"}).status_code == 404


class TestSearchingAndFiltering:
    def test_search_narrows(self):
        store, analysis_id = stocked()
        body = (
            client(store)
            .get("/api/findings", params={"analysis_id": analysis_id, "q": "bound to 60"})
            .json()
        )
        assert body["total"] == 1

    def test_a_verdict_filter_narrows(self):
        store, analysis_id = stocked()
        body = (
            client(store)
            .get(
                "/api/findings",
                params={"analysis_id": analysis_id, "verdict": "verified_broken"},
            )
            .json()
        )
        assert body["total"] == 2

    def test_repeating_a_filter_widens_it(self):
        store, analysis_id = stocked()
        body = (
            client(store)
            .get(
                "/api/findings",
                params=[
                    ("analysis_id", analysis_id),
                    ("verdict", "verified_broken"),
                    ("verdict", "unverifiable"),
                ],
            )
            .json()
        )
        assert body["total"] == 3

    def test_a_path_prefix_narrows(self):
        store, analysis_id = stocked()
        body = (
            client(store)
            .get("/api/findings", params={"analysis_id": analysis_id, "path_prefix": "docs/"})
            .json()
        )
        assert body["total"] == 2

    def test_actionable_only_drops_abstentions(self):
        store, analysis_id = stocked()
        body = (
            client(store)
            .get(
                "/api/findings",
                params={"analysis_id": analysis_id, "actionable_only": "true"},
            )
            .json()
        )
        assert body["total"] == 2

    def test_an_unknown_verdict_is_refused_rather_than_ignored(self):
        """A filter that silently does not filter is the worst kind of wrong answer."""
        store, analysis_id = stocked()
        response = client(store).get(
            "/api/findings", params={"analysis_id": analysis_id, "verdict": "probably_fine"}
        )
        assert response.status_code == 422
        assert "verified_broken" in str(response.json()["error"]["context"]["accepted"])

    def test_an_unknown_severity_is_refused(self):
        store, analysis_id = stocked()
        response = client(store).get(
            "/api/findings", params={"analysis_id": analysis_id, "severity": "catastrophic"}
        )
        assert response.status_code == 422

    def test_an_unknown_sort_field_is_refused(self):
        store, analysis_id = stocked()
        response = client(store).get(
            "/api/findings", params={"analysis_id": analysis_id, "sort": "vibes"}
        )
        assert response.status_code == 422


class TestSortingAndPaging:
    def test_the_default_order_is_the_report_order(self):
        store, analysis_id = stocked()
        found = store.get(analysis_id)
        assert found is not None
        body = client(store).get("/api/findings", params={"analysis_id": analysis_id}).json()
        assert [item["fingerprint"] for item in body["items"]] == [
            item.fingerprint for item in found.findings
        ]

    def test_sorting_by_path_is_stable(self):
        store, analysis_id = stocked()
        body = (
            client(store)
            .get("/api/findings", params={"analysis_id": analysis_id, "sort": "path"})
            .json()
        )
        paths = [item["path"] for item in body["items"]]
        assert paths == sorted(paths)

    def test_descending_reverses_the_order(self):
        store, analysis_id = stocked()
        api = client(store)
        ascending = api.get("/api/findings", params={"analysis_id": analysis_id}).json()
        descending = api.get(
            "/api/findings", params={"analysis_id": analysis_id, "direction": "desc"}
        ).json()
        assert [item["id"] for item in descending["items"]] == list(
            reversed([item["id"] for item in ascending["items"]])
        )

    def test_a_page_reports_the_whole_total(self):
        store, analysis_id = stocked()
        body = (
            client(store)
            .get("/api/findings", params={"analysis_id": analysis_id, "limit": 2})
            .json()
        )
        assert (len(body["items"]), body["total"], body["has_more"]) == (2, 3, True)


class TestOneFinding:
    def test_it_returns_the_whole_finding(self):
        store, analysis_id = stocked()
        found = store.get(analysis_id)
        assert found is not None
        identifier = finding_id(analysis_id, found.findings[0].fingerprint)
        body = client(store).get(f"/api/finding/{identifier}").json()
        assert body["id"] == identifier
        assert body["claim"]["raw_text"]
        assert body["evidence"]

    def test_the_row_and_the_detail_agree(self):
        store, analysis_id = stocked()
        api = client(store)
        row = api.get("/api/findings", params={"analysis_id": analysis_id}).json()["items"][0]
        detail = api.get(f"/api/finding/{row['id']}").json()
        assert (detail["rule_id"], detail["verdict"], detail["severity"]) == (
            row["rule_id"],
            row["verdict"],
            row["severity"],
        )

    def test_a_malformed_identifier_is_a_404(self):
        assert client().get("/api/finding/no-separator").status_code == 404

    def test_an_unknown_analysis_is_a_404(self):
        assert client().get("/api/finding/missing:abcdef").status_code == 404

    def test_an_unknown_fingerprint_in_a_real_analysis_is_a_404(self):
        _, analysis_id = stocked()
        store, _ = stocked()
        response = client(store).get(f"/api/finding/{analysis_id}:0000000000000000")
        assert response.status_code == 404
        assert response.json()["error"]["context"]["fingerprint"] == "0000000000000000"
