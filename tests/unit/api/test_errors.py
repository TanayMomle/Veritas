"""One body shape for every failure, and the right status behind it."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from veritas.api.errors import (
    ApiError,
    CapabilityUnavailableError,
    NotFoundError,
    install_error_handlers,
)
from veritas.shared.errors import (
    ConfigurationError,
    DomainValidationError,
    ParseError,
    PublishError,
    SourceUnavailableError,
    StorageError,
    VeritasError,
)


def raising(error: Exception) -> TestClient:
    """Return a client over an app whose one route raises ``error``."""
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/boom")
    def boom() -> None:
        raise error

    return TestClient(app, raise_server_exceptions=False)


class TestShape:
    def test_every_failure_uses_one_body(self):
        body = raising(NotFoundError("nothing here", thing="x")).get("/boom").json()
        assert set(body) == {"error"}
        assert set(body["error"]) == {"code", "message", "context"}

    def test_the_context_travels(self):
        body = raising(NotFoundError("nothing here", thing="x")).get("/boom").json()
        assert body["error"]["context"] == {"thing": "x"}

    def test_a_veritas_error_keeps_the_context_a_client_can_act_on(self):
        body = raising(StorageError("broken", reason="disk full")).get("/boom").json()
        assert body["error"]["context"] == {"reason": "disk full"}

    def test_a_server_side_path_never_reaches_the_client(self):
        """Where the store lives is the operator's business, not a caller's.

        The endpoint is unauthenticated by design, so an error that names an
        absolute path hands an anonymous caller the host's filesystem layout.
        The log still gets the whole context.
        """
        body = (
            raising(StorageError("broken", path="/srv/veritas/veritas.db", reason="locked"))
            .get("/boom")
            .json()
        )
        assert body["error"]["context"] == {"reason": "locked"}
        assert "/srv/veritas" not in str(body)


class TestClassification:
    @pytest.mark.parametrize(
        ("error", "status_code", "code"),
        [
            (NotFoundError("gone"), 404, "not_found"),
            (
                CapabilityUnavailableError("history", "not configured"),
                503,
                "capability_unavailable",
            ),
            (DomainValidationError("bad"), 422, "invalid_request"),
            (ConfigurationError("missing extra"), 503, "capability_unavailable"),
            (StorageError("unreadable"), 503, "storage_unavailable"),
            (SourceUnavailableError("no such revision"), 404, "source_unavailable"),
        ],
    )
    def test_it_maps_each_failure(self, error: Exception, status_code: int, code: str):
        response = raising(error).get("/boom")
        assert (response.status_code, response.json()["error"]["code"]) == (status_code, code)

    @pytest.mark.parametrize("error", [ParseError("bad file"), PublishError("no")])
    def test_an_unclassified_veritas_error_is_a_server_fault(self, error: VeritasError):
        """A failure nobody classified is a failure nobody has thought about."""
        response = raising(error).get("/boom")
        assert (response.status_code, response.json()["error"]["code"]) == (500, "internal_error")

    def test_a_router_may_choose_its_own_status(self):
        response = raising(ApiError(418, "teapot", "short and stout")).get("/boom")
        assert (response.status_code, response.json()["error"]["code"]) == (418, "teapot")


class TestMessages:
    def test_a_capability_refusal_repeats_the_reason_verbatim(self):
        detail = "Set VERITAS_REPOSITORY_ROOT to the directory repositories live under."
        body = raising(CapabilityUnavailableError("analysis", detail)).get("/boom").json()
        assert body["error"]["message"] == detail

    def test_a_capability_refusal_names_the_capability(self):
        body = raising(CapabilityUnavailableError("history", "off")).get("/boom").json()
        assert body["error"]["context"]["capability"] == "history"
