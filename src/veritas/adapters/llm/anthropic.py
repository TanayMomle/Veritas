"""Anthropic messages.

The API version header is pinned rather than defaulted: a future default that
changed the response shape would silently break the two lines below that read
it, and a provider adapter whose contract can move underneath it is not one a
patch can be trusted from.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar, Final

from veritas.adapters.llm.base import (
    TEMPERATURE,
    HttpProvider,
    first_text,
    read_count,
    read_mapping,
    read_sequence,
)
from veritas.analysis.remediation.models import Prompt, TokenUsage
from veritas.analysis.remediation.provider import ProviderName

__all__ = ["ANTHROPIC_API_VERSION", "ANTHROPIC_BASE_URL", "AnthropicProvider"]

#: The API root.
ANTHROPIC_BASE_URL: Final = "https://api.anthropic.com"

#: The response shape this adapter reads.
ANTHROPIC_API_VERSION: Final = "2023-06-01"


class AnthropicProvider(HttpProvider):
    """Completions over the Anthropic Messages API."""

    __slots__ = ()

    PROVIDER: ClassVar[ProviderName] = ProviderName.ANTHROPIC
    DEFAULT_BASE_URL: ClassVar[str] = ANTHROPIC_BASE_URL

    def _url(self) -> str:
        return f"{self.base_url}/v1/messages"

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_API_VERSION,
            "Content-Type": "application/json",
        }

    def _body(self, prompt: Prompt) -> dict[str, Any]:
        return {
            "model": self.model,
            "system": prompt.system,
            "messages": [{"role": "user", "content": prompt.user}],
            "temperature": TEMPERATURE,
            "max_tokens": self.max_output_tokens,
        }

    def _text(self, payload: Mapping[str, Any]) -> str:
        return first_text(read_sequence(payload.get("content")), "text")

    def _usage(self, payload: Mapping[str, Any]) -> TokenUsage:
        usage = read_mapping(payload.get("usage"))
        return TokenUsage(
            input_tokens=read_count(usage.get("input_tokens")),
            output_tokens=read_count(usage.get("output_tokens")),
        )
