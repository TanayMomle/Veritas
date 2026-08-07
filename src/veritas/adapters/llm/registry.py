"""Which provider a deployment configured, resolved once.

One table, and a function that reads settings. It exists so that adding a fifth
provider is a row rather than a branch somewhere in a composition root, and so
that the *only* place a provider class is named is a place with no logic in it.

The credential check is repeated here even though
:class:`~veritas.shared.config.Settings` already makes it. Settings validate a
deployment at startup; this validates the arguments it was handed, and a
provider built from a settings object somebody constructed in code has not been
through the environment loader at all.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from veritas.adapters.llm.anthropic import AnthropicProvider
from veritas.adapters.llm.base import HttpProvider
from veritas.adapters.llm.gemini import GeminiProvider
from veritas.adapters.llm.ollama import OllamaProvider
from veritas.adapters.llm.openai import OpenAiProvider
from veritas.adapters.llm.transport import Transport
from veritas.analysis.remediation.provider import LlmProvider, ProviderName
from veritas.shared.config import Settings
from veritas.shared.errors import ConfigurationError

__all__ = ["PROVIDERS", "build_llm_provider"]

#: Every provider Veritas ships an adapter for. Total over
#: :class:`~veritas.analysis.remediation.provider.ProviderName`, which a test
#: asserts - a name with no row would be a configuration value that loads and
#: then fails at the first completion.
PROVIDERS: Final[Mapping[ProviderName, type[HttpProvider]]] = MappingProxyType(
    {
        ProviderName.OPENAI: OpenAiProvider,
        ProviderName.ANTHROPIC: AnthropicProvider,
        ProviderName.GEMINI: GeminiProvider,
        ProviderName.OLLAMA: OllamaProvider,
    }
)


def build_llm_provider(settings: Settings, *, transport: Transport | None = None) -> LlmProvider:
    """Return the provider ``settings`` names.

    Args:
        settings: Process configuration. ``llm_provider``, ``llm_model``,
            ``llm_api_key``, ``llm_base_url``, ``llm_timeout_seconds`` and
            ``llm_max_output_tokens`` are read.
        transport: How requests are sent. ``None`` uses the standard library.

    Raises:
        ConfigurationError: If the provider is not one Veritas ships, or if it
            needs a credential and none was supplied.
    """
    try:
        name = ProviderName(settings.llm_provider)
    except ValueError:
        raise ConfigurationError(
            "No adapter exists for the configured model provider",
            variable="VERITAS_LLM_PROVIDER",
            value=settings.llm_provider,
            accepted=sorted(provider.value for provider in ProviderName),
        ) from None
    if settings.requires_api_key and not settings.llm_api_key:
        raise ConfigurationError(
            "The configured model provider needs an API key",
            variable="VERITAS_LLM_API_KEY",
            provider=name.value,
        )
    provider = PROVIDERS[name]
    return provider(
        api_key=settings.llm_api_key or "",
        model=settings.llm_model,
        base_url=(settings.llm_base_url or provider.DEFAULT_BASE_URL).rstrip("/"),
        max_output_tokens=settings.llm_max_output_tokens,
        timeout_seconds=float(settings.llm_timeout_seconds),
        transport=transport,
    )
