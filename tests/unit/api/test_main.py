"""``python -m veritas.api`` - the process entry point.

``uvicorn.run`` is replaced rather than called: binding a socket in a unit test
tests the operating system. What is asserted is everything around it - which
settings are read, what a configuration failure exits with, and that the app
handed to the server is the one the environment described.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI

from veritas.api import __main__ as entry
from veritas.shared.config import reset_settings_cache


@pytest.fixture(autouse=True)
def clean_settings() -> None:
    """Settings are cached process-wide; each test gets its own."""
    reset_settings_cache()


class Recorder:
    """Stands in for ``uvicorn.run`` and remembers what it was given."""

    def __init__(self) -> None:
        self.app: FastAPI | None = None
        self.kwargs: dict[str, Any] = {}

    def __call__(self, app: FastAPI, **kwargs: Any) -> None:
        self.app = app
        self.kwargs = kwargs


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    """Replace the server so ``main`` returns instead of listening."""
    recorder = Recorder()
    monkeypatch.setattr(uvicorn, "run", recorder)
    return recorder


class TestServing:
    def test_it_listens_on_loopback_by_default(
        self, served: Recorder, monkeypatch: pytest.MonkeyPatch
    ):
        """A dashboard with no authentication has no business binding publicly."""
        monkeypatch.setenv("VERITAS_DATABASE_URL", "memory://")
        assert entry.main() == entry.EXIT_OK
        assert served.kwargs["host"] == "127.0.0.1"
        assert served.kwargs["port"] == entry.DEFAULT_PORT

    def test_the_host_and_port_come_from_the_environment(
        self, served: Recorder, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("VERITAS_DATABASE_URL", "memory://")
        monkeypatch.setenv("VERITAS_API_HOST", "0.0.0.0")  # noqa: S104 - the setting under test
        monkeypatch.setenv("VERITAS_API_PORT", "9001")
        entry.main()
        assert (served.kwargs["host"], served.kwargs["port"]) == ("0.0.0.0", 9001)  # noqa: S104

    def test_a_nonsense_port_falls_back_rather_than_crashing(
        self, served: Recorder, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("VERITAS_DATABASE_URL", "memory://")
        monkeypatch.setenv("VERITAS_API_PORT", "http")
        entry.main()
        assert served.kwargs["port"] == entry.DEFAULT_PORT

    def test_it_serves_an_application(self, served: Recorder, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("VERITAS_DATABASE_URL", "memory://")
        entry.main()
        assert isinstance(served.app, FastAPI)

    def test_a_repository_root_reaches_the_application(
        self, served: Recorder, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ):
        monkeypatch.setenv("VERITAS_DATABASE_URL", "memory://")
        monkeypatch.setenv("VERITAS_REPOSITORY_ROOT", str(tmp_path))
        entry.main()
        assert served.app is not None
        capability = served.app.state.services.capabilities.get("analysis")
        assert capability is not None
        assert str(tmp_path) in capability.detail


class TestConfiguration:
    def test_a_rejected_setting_exits_with_the_configuration_code(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ):
        monkeypatch.setenv("VERITAS_LOG_LEVEL", "SHOUTING")
        assert entry.main() == entry.EXIT_CONFIGURATION
        assert "veritas-api:" in capsys.readouterr().err

    def test_origins_are_read_as_a_comma_separated_list(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("VERITAS_API_ORIGINS", "http://a.test, http://b.test ,")
        assert entry._origins() == ("http://a.test", "http://b.test")

    def test_no_origins_means_same_origin_only(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("VERITAS_API_ORIGINS", raising=False)
        assert entry._origins() == ()
