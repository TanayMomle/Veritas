"""``GET /analyses``, ``GET /analysis/{id}`` and ``POST /analyses``."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from tests.api import (
    DEMO,
    DEMO_IDENTIFIER,
    broken,
    client,
    demo_outcome,
    make_diagnostic,
    make_outcome,
    populated,
    unverifiable,
)
from veritas.adapters.storage import InMemoryOutcomeStore

START = datetime(2026, 8, 5, 9, 0, tzinfo=UTC)


def at(minute: int, **kwargs):
    """Return an outcome started ``minute`` minutes after the reference instant."""
    return make_outcome(started_at=START + timedelta(minutes=minute), **kwargs)


class TestHistory:
    def test_an_empty_store_is_an_empty_page_rather_than_a_404(self):
        response = client().get("/api/analyses")
        assert response.status_code == 200
        assert response.json()["total"] == 0

    def test_it_lists_newest_first(self):
        store = populated(at(0, head_revision="old"), at(5, head_revision="new"))
        body = client(store).get("/api/analyses").json()
        assert [item["target"]["head_revision"] for item in body["items"]] == ["new", "old"]

    def test_it_paginates_and_reports_the_whole_total(self):
        store = populated(*(at(minute) for minute in range(5)))
        body = client(store).get("/api/analyses", params={"limit": 2}).json()
        assert (len(body["items"]), body["total"], body["has_more"]) == (2, 5, True)

    def test_it_filters_by_repository(self):
        store = populated(at(0, repository="acme/widgets"), at(1, repository="acme/gadgets"))
        body = client(store).get("/api/analyses", params={"repository": "acme/gadgets"}).json()
        assert body["total"] == 1

    def test_it_filters_by_head_revision(self):
        store = populated(at(0, head_revision="abc"), at(1, head_revision="def"))
        body = client(store).get("/api/analyses", params={"head_revision": "abc"}).json()
        assert body["total"] == 1

    def test_a_row_carries_the_counters_beside_the_finding_count(self):
        store = populated(at(0, findings=(broken(), unverifiable())))
        row = client(store).get("/api/analyses").json()["items"][0]
        assert row["finding_count"] == 2
        assert row["broken_count"] == 1
        assert row["stats"]["files_scanned"] == 2

    def test_an_oversized_limit_is_refused_by_the_contract(self):
        assert client().get("/api/analyses", params={"limit": 10_000}).status_code == 422

    def test_a_negative_offset_is_refused_by_the_contract(self):
        assert client().get("/api/analyses", params={"offset": -1}).status_code == 422


class TestDetail:
    def test_an_unknown_identifier_is_a_404_with_a_reason(self):
        response = client().get("/api/analysis/nothing-here")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    def test_it_returns_the_analysis(self):
        store = InMemoryOutcomeStore()
        analysis_id = store.save(at(0, findings=(broken(),)))
        body = client(store).get(f"/api/analysis/{analysis_id}").json()
        assert body["analysis_id"] == analysis_id
        assert body["broken_count"] == 1

    def test_it_never_omits_a_diagnostic(self):
        store = InMemoryOutcomeStore()
        analysis_id = store.save(at(0, diagnostics=(make_diagnostic(),)))
        body = client(store).get(f"/api/analysis/{analysis_id}").json()
        assert len(body["diagnostics"]) == 1
        assert body["diagnostics"][0]["code"] == "parse_failed"

    def test_it_leads_with_the_actionable_findings(self):
        store = InMemoryOutcomeStore()
        analysis_id = store.save(at(0, findings=(unverifiable(), broken())))
        body = client(store).get(f"/api/analysis/{analysis_id}").json()
        assert [item["verdict"] for item in body["top_findings"]] == ["verified_broken"]

    def test_it_says_whether_two_revisions_were_compared(self):
        store = InMemoryOutcomeStore()
        analysis_id = store.save(at(0))
        body = client(store).get(f"/api/analysis/{analysis_id}").json()
        assert body["target"]["is_incremental"] is False


class TestRunningAnAnalysis:
    def test_without_a_repository_root_it_is_refused_with_the_setting_named(self):
        response = client().post("/api/analyses", json={"repository": "repo"})
        assert response.status_code == 503
        body = response.json()
        assert body["error"]["code"] == "capability_unavailable"
        assert "VERITAS_REPOSITORY_ROOT" in body["error"]["message"]

    def test_it_analyses_a_repository_under_the_root(self):
        response = client(repository_root=DEMO.parent).post(
            "/api/analyses", json={"repository": DEMO_IDENTIFIER}
        )
        assert response.status_code == 201
        body = response.json()
        assert body["target"]["repository"] == DEMO_IDENTIFIER
        assert body["finding_count"] > 0

    def test_what_it_analysed_is_readable_afterwards(self):
        api = client(repository_root=DEMO.parent)
        created = api.post("/api/analyses", json={"repository": DEMO_IDENTIFIER}).json()
        fetched = api.get(f"/api/analysis/{created['analysis_id']}").json()
        assert fetched == created

    def test_it_matches_what_the_engine_produced(self):
        """The dashboard must not disagree with the command line about a run."""
        api = client(repository_root=DEMO.parent)
        body = api.post("/api/analyses", json={"repository": DEMO_IDENTIFIER}).json()
        outcome = demo_outcome()
        assert body["finding_count"] == len(outcome.report.findings)
        assert body["broken_count"] == len(outcome.report.broken)
        assert body["diagnostic_count"] == len(outcome.diagnostics)

    def test_a_traversing_name_is_refused(self):
        response = client(repository_root=DEMO.parent).post(
            "/api/analyses", json={"repository": "../.."}
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_request"

    def test_an_unknown_repository_is_a_404(self):
        response = client(repository_root=DEMO.parent).post(
            "/api/analyses", json={"repository": "not-a-repository"}
        )
        assert response.status_code == 404

    def test_a_request_with_no_repository_is_refused(self):
        assert client(repository_root=DEMO.parent).post("/api/analyses", json={}).status_code == 422

    def test_an_unknown_field_is_refused_rather_than_ignored(self):
        response = client(repository_root=DEMO.parent).post(
            "/api/analyses", json={"repository": DEMO_IDENTIFIER, "deep": True}
        )
        assert response.status_code == 422
