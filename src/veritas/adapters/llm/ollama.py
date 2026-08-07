"""Ollama, running locally.

The one provider with no credential, which is why
:class:`~veritas.shared.config.Settings` has to know that a key is not always
required: a deployment pointing at ``localhost:11434`` has nothing to supply, and
demanding a placeholder would be a configuration error invented to satisfy a
validator.

``stream`` is sent explicitly as ``false``. Ollama streams by default, and a
streamed body is a sequence of JSON documents rather than one - which this
transport would read as a malformed answer. Saying so in the request is cheaper
than discovering it in the parser.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar, Final

from veritas.adapters.llm.base import (
    TEMPERATURE,
    HttpProvider,
    read_count,
    read_mapping,
    read_text,
)
from veritas.analysis.remediation.models import Prompt, TokenUsage
from veritas.analysis.remediation.provider import ProviderName

__all__ = ["OLLAMA_BASE_URL", "OllamaProvider"]

#: Where a local Ollama listens.
OLLAMA_BASE_URL: Final = "http://localhost:11434"


class OllamaProvider(HttpProvider):
    """Completions from a local or self-hosted Ollama server."""

    __slots__ = ()

    PROVIDER: ClassVar[ProviderName] = ProviderName.OLLAMA
    DEFAULT_BASE_URL: ClassVar[str] = OLLAMA_BASE_URL

    def _url(self) -> str:
        return f"{self.base_url}/api/chat"

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json"}

    def _body(self, prompt: Prompt) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": prompt.user},
            ],
            "stream": False,
            "options": {"temperature": TEMPERATURE, "num_predict": self.max_output_tokens},
        }

    def _text(self, payload: Mapping[str, Any]) -> str:
        return read_text(read_mapping(payload.get("message")).get("content"))

    def _usage(self, payload: Mapping[str, Any]) -> TokenUsage:
        return TokenUsage(
            input_tokens=read_count(payload.get("prompt_eval_count")),
            output_tokens=read_count(payload.get("eval_count")),
        )
