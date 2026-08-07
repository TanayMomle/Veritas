"""Google Gemini ``generateContent``.

The credential goes in a header, never in the query string. Gemini accepts
``?key=…`` and every example uses it; a key in a URL is a key in a proxy log, an
exception message and a crash report, which is exactly the leak
:mod:`veritas.adapters.llm.transport` is careful about elsewhere.

The model name is part of the path, so it is percent-encoded. It comes from
configuration rather than from a finding, but a path built by concatenation is a
path that eventually carries a slash somebody did not expect.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar, Final
from urllib.parse import quote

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

__all__ = ["GEMINI_BASE_URL", "GeminiProvider"]

#: The API root.
GEMINI_BASE_URL: Final = "https://generativelanguage.googleapis.com"

#: The API version this adapter reads. Pinned for the reason the Anthropic
#: adapter pins its version header.
GEMINI_API_VERSION: Final = "v1beta"


class GeminiProvider(HttpProvider):
    """Completions over the Gemini generative language API."""

    __slots__ = ()

    PROVIDER: ClassVar[ProviderName] = ProviderName.GEMINI
    DEFAULT_BASE_URL: ClassVar[str] = GEMINI_BASE_URL

    def _url(self) -> str:
        model = quote(self.model, safe="")
        return f"{self.base_url}/{GEMINI_API_VERSION}/models/{model}:generateContent"

    def _headers(self) -> dict[str, str]:
        return {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }

    def _body(self, prompt: Prompt) -> dict[str, Any]:
        return {
            "systemInstruction": {"parts": [{"text": prompt.system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt.user}]}],
            "generationConfig": {
                "temperature": TEMPERATURE,
                "maxOutputTokens": self.max_output_tokens,
            },
        }

    def _text(self, payload: Mapping[str, Any]) -> str:
        candidates = read_sequence(payload.get("candidates"))
        if not candidates:
            return ""
        content = read_mapping(read_mapping(candidates[0]).get("content"))
        return first_text(read_sequence(content.get("parts")), "text")

    def _usage(self, payload: Mapping[str, Any]) -> TokenUsage:
        usage = read_mapping(payload.get("usageMetadata"))
        return TokenUsage(
            input_tokens=read_count(usage.get("promptTokenCount")),
            output_tokens=read_count(usage.get("candidatesTokenCount")),
        )
