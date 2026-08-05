"""Isolation for the command-line tests.

Two pieces of process-wide state would otherwise leak between tests and,
occasionally, from the developer's own shell: the settings cache and the log
handler the entry point installs. Both are reset around every test, so a run is
reproducible whatever ``VERITAS_*`` happens to be exported.
"""

from __future__ import annotations

import logging
import os

import pytest

from veritas.shared.config import ENV_PREFIX, reset_settings_cache
from veritas.shared.logging import ROOT_LOGGER_NAME


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Run each test against default settings and a fresh log handler."""
    for name in [key for key in os.environ if key.startswith(ENV_PREFIX)]:
        monkeypatch.delenv(name, raising=False)
    reset_settings_cache()
    yield
    reset_settings_cache()
    logger = logging.getLogger(ROOT_LOGGER_NAME)
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
