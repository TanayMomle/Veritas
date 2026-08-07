"""OpenAI chat completions.

Five methods over :class:`~veritas.adapters.llm.base.HttpProvider`: where the
endpoint is, what the headers are, what the body looks like, where the answer
sits and where the counts sit. Everything else is shared.

The system instruction travels as a message with the ``system`` role, which is
this API's shape. Anthropic and Gemini take it as a separate field - the reason
:class:`~veritas.analysis.remediation.models.Prompt` keeps the two apart rather
than handing every adapter a pre-assembled message list.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar, Final

from veritas.adapters.llm.base import (
    TEMPERATURE,
    HttpProvider,
    read_count,
    read_mapping,
    read_sequence,
    read_text,
)
from veritas.analysis.remediation.models import Prompt, TokenUsage
from veritas.analysis.remediation.provider import ProviderName

__all__ = ["OPENAI_BASE_URL", "OpenAiProvider"]

#: The API root. Configurable, so an Azure deployment or a compatible gateway
#: needs no second adapter.
OPENAI_BASE_URL: Final = "https://api.openai.com/v1"


class OpenAiProvider(HttpProvider):
    """Chat completions over the OpenAI REST API."""

    __slots__ = ()

    PROVIDER: ClassVar[ProviderName] = ProviderName.OPENAI
    DEFAULT_BASE_URL: ClassVar[str] = OPENAI_BASE_URL

    def _url(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _body(self, prompt: Prompt) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": prompt.user},
            ],
            "temperature": TEMPERATURE,
            "max_completion_tokens": self.max_output_tokens,
        }

    def _text(self, payload: Mapping[str, Any]) -> str:
        choices = read_sequence(payload.get("choices"))
        if not choices:
            return ""
        message = read_mapping(read_mapping(choices[0]).get("message"))
        return read_text(message.get("content"))

    def _usage(self, payload: Mapping[str, Any]) -> TokenUsage:
        usage = read_mapping(payload.get("usage"))
        return TokenUsage(
            input_tokens=read_count(usage.get("prompt_tokens")),
            output_tokens=read_count(usage.get("completion_tokens")),
        )
