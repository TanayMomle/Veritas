"""Model providers, over one standard-library HTTP transport.

Four adapters for :class:`~veritas.analysis.remediation.provider.LlmProvider` -
OpenAI, Anthropic, Gemini and Ollama - and none of them carries a vendor SDK.
The whole layer is :mod:`urllib.request` plus :mod:`json`, which is why
remediation needs **no install extra**: the same property that lets phase 6 keep
analysis history without one.

Nothing here reasons about documentation. An adapter builds a request from a
prompt it was given and reads an answer out of a response; it cannot construct a
finding, and an architecture test proves it cannot even import the code that
would let it.
"""

from veritas.adapters.llm.anthropic import AnthropicProvider
from veritas.adapters.llm.base import HttpProvider
from veritas.adapters.llm.gemini import GeminiProvider
from veritas.adapters.llm.ollama import OllamaProvider
from veritas.adapters.llm.openai import OpenAiProvider
from veritas.adapters.llm.registry import PROVIDERS, build_llm_provider
from veritas.adapters.llm.transport import Request, Response, Transport, urllib_transport

__all__ = [
    "PROVIDERS",
    "AnthropicProvider",
    "GeminiProvider",
    "HttpProvider",
    "OllamaProvider",
    "OpenAiProvider",
    "Request",
    "Response",
    "Transport",
    "build_llm_provider",
    "urllib_transport",
]
