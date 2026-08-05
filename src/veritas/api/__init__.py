"""The dashboard's HTTP surface.

An outer adapter, on the same terms as :mod:`veritas.adapters.github`: it reads
what the engine produced and renders it, and it cannot compute a finding. See
``docs/adr/0009-dashboard-and-persistence.md`` and
``docs/architecture/dashboard.md``.

Importing this package requires the ``service`` extra. The failure names it,
rather than surfacing as a bare ``ImportError`` from a module nobody asked for
(``docs/adr/0003-optional-embeddings.md`` §2).
"""

from veritas.shared.errors import ConfigurationError

try:  # pragma: no cover - exercised by the extras job, not by the suite
    import fastapi as _fastapi
except ImportError as _error:  # pragma: no cover - same
    raise ConfigurationError(
        "The dashboard API needs the 'service' extra: pip install 'veritas[service]'",
        missing="fastapi",
    ) from _error

del _fastapi

from veritas.api.app import API_PREFIX, create_app  # noqa: E402 - after the extras guard

__all__ = ["API_PREFIX", "create_app"]
