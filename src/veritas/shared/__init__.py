"""Shared kernel: configuration, logging, errors and text/path utilities.

``veritas.shared`` is a leaf package. It may be imported by any layer and must
never import from ``veritas.core``, ``veritas.analysis`` or ``veritas.adapters``.
That rule is what keeps it free of domain knowledge and safe to depend on
everywhere.
"""

from veritas.shared.config import Settings, load_settings, reset_settings_cache
from veritas.shared.errors import (
    AnalysisError,
    ConfigurationError,
    DocumentExtractionError,
    DomainValidationError,
    IntegrationError,
    ParseError,
    PublishError,
    SourceUnavailableError,
    StorageError,
    UnsupportedLanguageError,
    VeritasError,
)
from veritas.shared.logging import LogFormat, configure_logging, get_logger, log_context
from veritas.shared.paths import is_within, normalize_repo_path, relative_to_root
from veritas.shared.text import (
    normalize_symbol_reference,
    normalize_whitespace,
    stable_fingerprint,
    truncate,
)

__all__ = [
    "AnalysisError",
    "ConfigurationError",
    "DocumentExtractionError",
    "DomainValidationError",
    "IntegrationError",
    "LogFormat",
    "ParseError",
    "PublishError",
    "Settings",
    "SourceUnavailableError",
    "StorageError",
    "UnsupportedLanguageError",
    "VeritasError",
    "configure_logging",
    "get_logger",
    "is_within",
    "load_settings",
    "log_context",
    "normalize_repo_path",
    "normalize_symbol_reference",
    "normalize_whitespace",
    "relative_to_root",
    "reset_settings_cache",
    "stable_fingerprint",
    "truncate",
]
