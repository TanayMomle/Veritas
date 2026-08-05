"""``python -m veritas.api`` - serve the dashboard API.

Deliberately not a subcommand of ``veritas``. The command line is frozen phase 4
work and is dependency-free by an architecture test
(``docs/adr/0007-cli-report-surface.md`` §5); adding ``veritas serve`` would put
an import of the ``service`` extra inside a layer that must import nothing but
the standard library.

Configuration is environment variables, like everything else Veritas reads:

``VERITAS_DATABASE_URL``
    Where analyses are kept. ``memory://`` keeps nothing and says so.
``VERITAS_REPOSITORY_ROOT``
    Directory repositories may be analysed from. Unset means ``POST /analyses``
    is not offered - and is reported as such rather than failing per request.
``VERITAS_API_HOST``, ``VERITAS_API_PORT``
    Where to listen. Defaults to loopback, because a dashboard with no
    authentication has no business binding a public interface.
``VERITAS_API_ORIGINS``
    Comma-separated browser origins allowed to call the API. Needed only while
    the SPA is served by a development server on another port.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Final

import uvicorn

from veritas.api.app import create_app
from veritas.shared.config import load_settings
from veritas.shared.errors import VeritasError
from veritas.shared.logging import configure_logging, get_logger

_LOG = get_logger(__name__)

DEFAULT_HOST: Final = "127.0.0.1"
DEFAULT_PORT: Final = 8000

#: The command line's codes, restated rather than imported: ``veritas.api`` may
#: import ``veritas.cli``, but depending on it for two integers would couple the
#: dashboard's lifetime to a frozen surface for no benefit.
EXIT_OK: Final = 0
EXIT_CONFIGURATION: Final = 3


def main(argv: list[str] | None = None) -> int:
    """Serve the API. Returns the process exit status."""
    del argv  # No options: everything is an environment variable.
    try:
        settings = load_settings()
        configure_logging(level=settings.log_level, log_format=settings.log_format)
        root = os.environ.get("VERITAS_REPOSITORY_ROOT", "").strip()
        app = create_app(
            settings,
            repository_root=Path(root) if root else None,
            allowed_origins=_origins(),
        )
    except VeritasError as error:
        sys.stderr.write(f"veritas-api: {error}\n")
        return EXIT_CONFIGURATION

    host = os.environ.get("VERITAS_API_HOST", DEFAULT_HOST).strip() or DEFAULT_HOST
    port = _port()
    _LOG.info("serving the dashboard api", extra={"host": host, "port": port})
    uvicorn.run(app, host=host, port=port, log_config=None)
    return EXIT_OK


def _origins() -> tuple[str, ...]:
    """Return the browser origins permitted to call the API."""
    raw = os.environ.get("VERITAS_API_ORIGINS", "")
    return tuple(origin.strip() for origin in raw.split(",") if origin.strip())


def _port() -> int:
    """Return the port to listen on, falling back to the default."""
    raw = os.environ.get("VERITAS_API_PORT", "").strip()
    if not raw.isdigit():
        return DEFAULT_PORT
    return int(raw)


if __name__ == "__main__":  # pragma: no cover - process entry point
    raise SystemExit(main())
