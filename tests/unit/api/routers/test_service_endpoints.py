"""``GET /capabilities`` and ``GET /health`` - what a client calls first."""

from __future__ import annotations

from tests.api import client
from veritas.adapters.storage import InMemoryOutcomeStore
from veritas.api.capabilities import Capability


class TestCapabilities:
    def test_it_answers_over_an_empty_store(self):
        response = client().get("/api/capabilities")
        assert response.status_code == 200

    def test_every_capability_carries_a_reason(self):
        body = client().get("/api/capabilities").json()
        assert body["capabilities"]
        for capability in body["capabilities"]:
            assert capability["detail"].strip()

    def test_it_reports_both_version_numbers(self):
        body = client().get("/api/capabilities").json()
        assert body["report_schema_version"] == 1
        assert body["api_version"]

    def test_an_ephemeral_deployment_says_history_is_unavailable(self):
        body = client(InMemoryOutcomeStore(), durable=False).get("/api/capabilities").json()
        history = next(item for item in body["capabilities"] if item["name"] == Capability.HISTORY)
        assert not history["available"]
        assert "VERITAS_DATABASE_URL" in history["detail"]


class TestHealth:
    def test_it_reports_ok(self):
        body = client().get("/api/health").json()
        assert body["status"] == "ok"

    def test_it_carries_the_versions_and_the_capabilities(self):
        body = client().get("/api/health").json()
        assert body["version"]
        assert body["report_schema_version"] == 1
        assert body["api_version"]
        assert body["capabilities"]

    def test_it_answers_without_reading_the_store(self):
        """A liveness check that a slow database can fail is not a liveness check."""

        class Refusing(InMemoryOutcomeStore):
            def list_analyses(self, **_: object) -> None:  # type: ignore[override]
                raise AssertionError("health must not touch the store")

            def list_repositories(self) -> None:  # type: ignore[override]
                raise AssertionError("health must not touch the store")

        assert client(Refusing()).get("/api/health").status_code == 200
