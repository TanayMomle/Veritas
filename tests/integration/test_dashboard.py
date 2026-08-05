"""The whole dashboard, end to end, against a real repository and a real file.

A real analysis of the fixture repository, saved to a SQLite database on disk,
read back through the HTTP surface, and compared to what the command line
renders for the same run. Every layer phase 6 added is in the path, and the
assertion that matters is the last one: **the dashboard reports exactly what the
engine decided, and nothing else.**
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api import DEMO, DEMO_IDENTIFIER, build_app, demo_outcome
from veritas.adapters.storage import SqliteOutcomeStore
from veritas.cli.render.json_report import outcome_json


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    """Return a client over a real SQLite store and a real repository root."""
    store = SqliteOutcomeStore(tmp_path / "veritas.db")
    return TestClient(build_app(store, repository_root=DEMO.parent, durable=True))


class TestTheWholeJourney:
    def test_a_reader_can_go_from_nothing_to_one_finding(self, api: TestClient):
        assert api.get("/api/repositories").json()["total"] == 0

        created = api.post("/api/analyses", json={"repository": DEMO_IDENTIFIER})
        assert created.status_code == 201
        analysis_id = created.json()["analysis_id"]

        repositories = api.get("/api/repositories").json()
        assert [item["repository"] for item in repositories["items"]] == [DEMO_IDENTIFIER]

        history = api.get("/api/analyses", params={"repository": DEMO_IDENTIFIER}).json()
        assert [item["analysis_id"] for item in history["items"]] == [analysis_id]

        detail = api.get(f"/api/analysis/{analysis_id}").json()
        assert detail["broken_count"] > 0
        assert detail["diagnostics"], "the fixture repository has a file that fails to parse"

        rows = api.get(
            "/api/findings", params={"analysis_id": analysis_id, "actionable_only": "true"}
        ).json()
        assert rows["total"] == detail["broken_count"]

        finding = api.get(f"/api/finding/{rows['items'][0]['id']}").json()
        assert finding["evidence"], "a proven break must cite the code"

        statistics = api.get("/api/statistics", params={"repository": DEMO_IDENTIFIER}).json()
        assert statistics["latest_analysis_id"] == analysis_id

    def test_capabilities_describe_the_deployment_that_answered(self, api: TestClient):
        body = api.get("/api/capabilities").json()
        by_name = {item["name"]: item for item in body["capabilities"]}
        assert by_name["history"]["available"]
        assert by_name["analysis"]["available"]
        assert not by_name["revision_comparison"]["available"]

    def test_an_analysis_survives_a_restart(self, tmp_path: Path):
        path = tmp_path / "veritas.db"
        first = TestClient(build_app(SqliteOutcomeStore(path), repository_root=DEMO.parent))
        analysis_id = first.post("/api/analyses", json={"repository": DEMO_IDENTIFIER}).json()[
            "analysis_id"
        ]

        second = TestClient(build_app(SqliteOutcomeStore(path), repository_root=DEMO.parent))
        assert second.get(f"/api/analysis/{analysis_id}").status_code == 200


class TestAgreementWithTheEngine:
    """The dashboard re-derives nothing, and this is where that is proven."""

    def test_the_findings_are_the_engine_s_findings_in_the_engine_s_order(self, api: TestClient):
        analysis_id = api.post("/api/analyses", json={"repository": DEMO_IDENTIFIER}).json()[
            "analysis_id"
        ]
        rows = api.get("/api/findings", params={"analysis_id": analysis_id, "limit": 200}).json()
        expected = demo_outcome().report.findings
        assert [item["fingerprint"] for item in rows["items"]] == [
            finding.fingerprint for finding in expected
        ]

    def test_every_counter_matches_the_command_line_document(self, api: TestClient):
        analysis_id = api.post("/api/analyses", json={"repository": DEMO_IDENTIFIER}).json()[
            "analysis_id"
        ]
        detail = api.get(f"/api/analysis/{analysis_id}").json()
        document = outcome_json(demo_outcome())
        assert detail["stats"] == document["stats"]
        assert detail["counts"] == document["counts"]
        assert detail["diagnostic_count"] == len(document["diagnostics"])

    def test_each_finding_carries_the_same_verdict_and_evidence(self, api: TestClient):
        analysis_id = api.post("/api/analyses", json={"repository": DEMO_IDENTIFIER}).json()[
            "analysis_id"
        ]
        document = outcome_json(demo_outcome())
        for expected in document["findings"]:
            body = api.get(f"/api/finding/{analysis_id}:{expected['fingerprint']}").json()
            assert body["verdict"] == expected["verdict"]
            assert body["severity"] == expected["severity"]
            assert body["message"] == expected["message"]
            assert len(body["evidence"]) == len(expected["evidence"])
