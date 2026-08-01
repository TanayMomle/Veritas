"""The domain core: models and ports.

``veritas.core`` describes what Veritas reasons about and the boundaries it
reasons across. It contains no I/O, no framework and no third-party runtime
dependency, and it imports nothing from Veritas except ``veritas.shared``.

Everything else in the system - parsers, extractors, rules, the CLI, the GitHub
adapter, the dashboard API - depends on this package. This package depends on
none of them.
"""

from veritas.core import models, ports

__all__ = ["models", "ports"]
