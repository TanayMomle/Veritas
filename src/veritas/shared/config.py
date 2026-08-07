"""Typed application settings, loaded from the environment.

Implemented with the standard library on purpose. ``pydantic-settings`` is the
conventional choice, but it would make ``pydantic`` a hard dependency of the
domain core - and the core is deliberately dependency-free so it can run inside
a CI job or a pre-commit hook without a heavyweight install. The surface here is
a dozen settings; a typed loader is cheaper than that constraint.

Every value is read exactly once through :func:`load_settings`, which caches the
result. Tests call :func:`reset_settings_cache` to get a clean slate.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from typing import Final

from veritas.shared.errors import ConfigurationError
from veritas.shared.logging import LogFormat

__all__ = [
    "ENV_PREFIX",
    "KEYLESS_LLM_PROVIDERS",
    "LLM_PROVIDERS",
    "Settings",
    "load_settings",
    "reset_settings_cache",
]

ENV_PREFIX: Final = "VERITAS_"

_TRUE_VALUES: Final[frozenset[str]] = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES: Final[frozenset[str]] = frozenset({"0", "false", "no", "off"})
_LOG_LEVELS: Final[frozenset[str]] = frozenset({"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"})
_LOG_FORMATS: Final[frozenset[str]] = frozenset({"console", "json"})

# The providers a remediation adapter exists for. Spelled here rather than
# imported from ``veritas.analysis.remediation``: this module is the leaf kernel
# and imports nothing from ``veritas``. A test asserts the two lists agree, which
# is the cost of the layering rule and a cheaper one than inverting it.
LLM_PROVIDERS: Final[frozenset[str]] = frozenset({"openai", "anthropic", "gemini", "ollama"})

# Providers that authenticate with nothing, because they run on the machine that
# calls them. Demanding a key for one of these would be a configuration error
# invented to satisfy a validator.
KEYLESS_LLM_PROVIDERS: Final[frozenset[str]] = frozenset({"ollama"})

# Defaults live here rather than being read back off the class: `slots=True`
# replaces class-level defaults with slot descriptors, so `Settings.field` is
# not the default value.
DEFAULT_LOG_LEVEL: Final = "INFO"
DEFAULT_LOG_FORMAT: Final[LogFormat] = "console"
DEFAULT_DATABASE_URL: Final = "sqlite:///./veritas.db"
DEFAULT_MAX_FILE_BYTES: Final = 1_048_576
DEFAULT_ANALYSIS_TIMEOUT_SECONDS: Final = 120
DEFAULT_EMBEDDINGS_ENABLED: Final = False
DEFAULT_EMBEDDING_MODEL: Final = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_REMEDIATION_ENABLED: Final = False
DEFAULT_LLM_PROVIDER: Final = "anthropic"
DEFAULT_LLM_MODEL: Final = "claude-sonnet-5"
DEFAULT_LLM_TIMEOUT_SECONDS: Final = 60
DEFAULT_LLM_MAX_OUTPUT_TOKENS: Final = 1024
MINIMUM_MAX_FILE_BYTES: Final = 1024


def _env_name(setting: str) -> str:
    return f"{ENV_PREFIX}{setting.upper()}"


def _read_str(env: Mapping[str, str], setting: str, default: str) -> str:
    return env.get(_env_name(setting), default).strip()


def _read_optional_str(env: Mapping[str, str], setting: str) -> str | None:
    value = env.get(_env_name(setting), "").strip()
    return value or None


def _read_bool(env: Mapping[str, str], setting: str, default: bool) -> bool:
    raw = env.get(_env_name(setting))
    if raw is None or not raw.strip():
        return default
    normalised = raw.strip().lower()
    if normalised in _TRUE_VALUES:
        return True
    if normalised in _FALSE_VALUES:
        return False
    raise ConfigurationError(
        "Expected a boolean value",
        variable=_env_name(setting),
        value=raw,
        accepted=sorted(_TRUE_VALUES | _FALSE_VALUES),
    )


def _read_int(env: Mapping[str, str], setting: str, default: int, *, minimum: int = 1) -> int:
    raw = env.get(_env_name(setting))
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        raise ConfigurationError(
            "Expected an integer value", variable=_env_name(setting), value=raw
        ) from None
    if value < minimum:
        raise ConfigurationError(
            "Value is below the permitted minimum",
            variable=_env_name(setting),
            value=value,
            minimum=minimum,
        )
    return value


def _read_choice(
    env: Mapping[str, str], setting: str, default: str, allowed: frozenset[str]
) -> str:
    value = _read_str(env, setting, default)
    if value not in allowed:
        raise ConfigurationError(
            "Value is not one of the accepted choices",
            variable=_env_name(setting),
            value=value,
            accepted=sorted(allowed),
        )
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    """Process-wide configuration.

    Field names map to environment variables by upper-casing and prefixing with
    ``VERITAS_`` - ``log_level`` reads ``VERITAS_LOG_LEVEL``.
    """

    log_level: str = DEFAULT_LOG_LEVEL
    log_format: LogFormat = DEFAULT_LOG_FORMAT

    database_url: str = DEFAULT_DATABASE_URL

    #: Files larger than this are skipped rather than parsed. Generated code and
    #: vendored bundles are the common case and they poison both the symbol
    #: table and the runtime budget.
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES

    #: Upper bound for a single analysis run. Enforced by the pipeline so a
    #: pathological repository cannot pin a worker indefinitely.
    analysis_timeout_seconds: int = DEFAULT_ANALYSIS_TIMEOUT_SECONDS

    #: Heuristic prose linking. Off by default: it requires the ``embeddings``
    #: extra and can only ever produce LIKELY_STALE findings, never
    #: VERIFIED_BROKEN ones.
    embeddings_enabled: bool = DEFAULT_EMBEDDINGS_ENABLED
    embedding_model: str = DEFAULT_EMBEDDING_MODEL

    #: LLM-backed fix drafting. Off by default; never influences a verdict.
    remediation_enabled: bool = DEFAULT_REMEDIATION_ENABLED
    #: Which model provider drafts a patch. One of :data:`LLM_PROVIDERS`.
    llm_provider: str = DEFAULT_LLM_PROVIDER
    llm_model: str = DEFAULT_LLM_MODEL
    llm_api_key: str | None = field(default=None, repr=False)
    #: The provider's API root, or ``None`` for its documented default. Set for a
    #: self-hosted Ollama, a compatible gateway or an enterprise endpoint.
    llm_base_url: str | None = None
    #: How long one completion may take. Generous next to an HTTP call: a model
    #: answers in seconds, and a remediation that times out costs a suggestion
    #: rather than an analysis.
    llm_timeout_seconds: int = DEFAULT_LLM_TIMEOUT_SECONDS
    #: Upper bound on a drafted answer. A patch plus two sentences.
    llm_max_output_tokens: int = DEFAULT_LLM_MAX_OUTPUT_TOKENS

    def __post_init__(self) -> None:
        if self.llm_provider not in LLM_PROVIDERS:
            raise ConfigurationError(
                "Value is not one of the accepted choices",
                variable=_env_name("llm_provider"),
                value=self.llm_provider,
                accepted=sorted(LLM_PROVIDERS),
            )
        if self.remediation_enabled and self.requires_api_key and not self.llm_api_key:
            raise ConfigurationError(
                "Remediation is enabled but no API key was supplied",
                required=_env_name("llm_api_key"),
                provider=self.llm_provider,
            )

    @property
    def requires_api_key(self) -> bool:
        """Whether the configured provider authenticates at all.

        A local Ollama does not, so phase 0's flat "remediation implies a key"
        rule became wrong the moment a second provider existed. It was written
        when there was one, and it is narrowed here rather than dropped.
        """
        return self.llm_provider not in KEYLESS_LLM_PROVIDERS

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Build settings from ``env`` (defaults to ``os.environ``)."""
        source = os.environ if env is None else env
        log_format = _read_choice(source, "log_format", DEFAULT_LOG_FORMAT, _LOG_FORMATS)
        return cls(
            log_level=_read_choice(source, "log_level", DEFAULT_LOG_LEVEL, _LOG_LEVELS),
            # _read_choice already restricted this to the LogFormat literals;
            # the ternary is what lets the type checker see that.
            log_format="json" if log_format == "json" else "console",
            database_url=_read_str(source, "database_url", DEFAULT_DATABASE_URL),
            max_file_bytes=_read_int(
                source, "max_file_bytes", DEFAULT_MAX_FILE_BYTES, minimum=MINIMUM_MAX_FILE_BYTES
            ),
            analysis_timeout_seconds=_read_int(
                source, "analysis_timeout_seconds", DEFAULT_ANALYSIS_TIMEOUT_SECONDS
            ),
            embeddings_enabled=_read_bool(source, "embeddings_enabled", DEFAULT_EMBEDDINGS_ENABLED),
            embedding_model=_read_str(source, "embedding_model", DEFAULT_EMBEDDING_MODEL),
            remediation_enabled=_read_bool(
                source, "remediation_enabled", DEFAULT_REMEDIATION_ENABLED
            ),
            llm_provider=_read_choice(source, "llm_provider", DEFAULT_LLM_PROVIDER, LLM_PROVIDERS),
            llm_model=_read_str(source, "llm_model", DEFAULT_LLM_MODEL),
            llm_api_key=_read_optional_str(source, "llm_api_key"),
            llm_base_url=_read_optional_str(source, "llm_base_url"),
            llm_timeout_seconds=_read_int(
                source, "llm_timeout_seconds", DEFAULT_LLM_TIMEOUT_SECONDS
            ),
            llm_max_output_tokens=_read_int(
                source, "llm_max_output_tokens", DEFAULT_LLM_MAX_OUTPUT_TOKENS
            ),
        )

    def describe(self) -> Mapping[str, object]:
        """Return a log-safe view of the settings, with secrets redacted."""
        return {
            item.name: ("***" if not item.repr else getattr(self, item.name))
            for item in fields(self)
        }


_cached: Settings | None = None


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Return the process-wide settings, building them on first use."""
    global _cached  # noqa: PLW0603 - deliberate process-level singleton
    if _cached is None:
        _cached = Settings.from_env(env)
    return _cached


def reset_settings_cache() -> None:
    """Discard the cached settings. Intended for tests and CLI re-entry."""
    global _cached  # noqa: PLW0603 - deliberate process-level singleton
    _cached = None
