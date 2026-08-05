"""Assembling the application: what is decided at startup, and what is exposed."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api import broken, build_app, client, make_outcome
from veritas.adapters.storage import InMemoryOutcomeStore, SqliteOutcomeStore
from veritas.api import dependencies
from veritas.api.app import API_PREFIX, create_app, services_of
from veritas.shared.config import Settings, reset_settings_cache
from veritas.shared.errors import ConfigurationError


class TestAssembly:
    def test_every_route_is_under_one_prefix(self):
        """So the built dashboard can be served from the same origin."""
        app = build_app()
        paths = [str(getattr(route, "path", "")) for route in app.routes]
        declared = [path for path in paths if path and not path.startswith("/docs/")]
        assert declared, "the application declared no routes"
        assert all(path.startswith(API_PREFIX) for path in declared), declared

    def test_the_openapi_document_is_served(self):
        response = client().get(f"{API_PREFIX}/openapi.json")
        assert response.status_code == 200
        assert "/api/findings" in response.json()["paths"]

    def test_the_store_is_chosen_once_at_startup(self, tmp_path: Path):
        reset_settings_cache()
        settings = Settings(database_url=f"sqlite:///{tmp_path / 'veritas.db'}")
        app = create_app(settings, version="0.1.0")
        services = services_of(app)
        assert isinstance(services.store, SqliteOutcomeStore)
        assert services.durable

    def test_an_injected_store_is_used_as_given(self):
        store = InMemoryOutcomeStore()
        assert services_of(build_app(store)).store is store

    def test_the_version_is_read_from_the_package_when_not_supplied(self):
        reset_settings_cache()
        app = create_app(Settings(database_url="memory://"))
        assert services_of(app).capabilities.version

    def test_settings_are_loaded_from_the_environment_when_not_supplied(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        reset_settings_cache()
        monkeypatch.setenv("VERITAS_DATABASE_URL", "memory://")
        app = create_app()
        assert not services_of(app).durable
        reset_settings_cache()


class TestWithoutTheParsingExtra:
    """The read surface must not need an engine it will never call.

    `PythonAdapter` raises in its constructor without the `parsing` extra. If
    that escaped `create_app`, a deployment would fail to start rather than
    serve `GET /capabilities` — the one response that would have explained what
    was missing.
    """

    def test_the_application_still_starts(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(dependencies, "build_pipeline", _refuse)
        app = build_app()
        assert services_of(app).pipeline is None

    def test_reading_stored_analyses_still_works(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(dependencies, "build_pipeline", _refuse)
        store = InMemoryOutcomeStore()
        store.save(make_outcome(findings=(broken(),)))
        api = TestClient(build_app(store))
        assert api.get("/api/repositories").json()["total"] == 1

    def test_the_capability_names_the_missing_extra(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(dependencies, "build_pipeline", _refuse)
        body = TestClient(build_app()).get("/api/capabilities").json()
        analysis = next(item for item in body["capabilities"] if item["name"] == "analysis")
        assert not analysis["available"]
        assert "'parsing' extra" in analysis["detail"]

    def test_requesting_an_analysis_is_refused_rather_than_crashing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        monkeypatch.setattr(dependencies, "build_pipeline", _refuse)
        api = TestClient(build_app(repository_root=tmp_path))
        response = api.post("/api/analyses", json={"repository": "anything"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "capability_unavailable"


def _refuse(*_: object, **__: object) -> None:
    """Stand in for a composition root that cannot build an engine."""
    raise ConfigurationError("the parsing extra is not installed")


class TestBrowserOrigins:
    def test_no_origin_is_allowed_by_default(self):
        response = client().get("/api/capabilities", headers={"Origin": "http://elsewhere.test"})
        assert "access-control-allow-origin" not in response.headers

    def test_a_configured_origin_is_allowed(self):
        app = create_app(
            Settings(database_url="memory://"),
            version="0.1.0",
            allowed_origins=("http://localhost:5173",),
        )
        response = TestClient(app).get(
            "/api/capabilities", headers={"Origin": "http://localhost:5173"}
        )
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
