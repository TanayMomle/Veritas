"""Four providers, one contract - and the shape each one gets to itself.

The shared behaviour is parametrised over every adapter, because a provider that
leaked its key into an error or read a failure as an answer would be a defect in
whichever one was written last. What differs - the URL, the request shape, where
the answer sits - is asserted per provider against a recorded response.
"""

from __future__ import annotations

import pytest

from tests.remediation import RecordingTransport, json_response
from veritas.adapters.llm.anthropic import ANTHROPIC_API_VERSION, AnthropicProvider
from veritas.adapters.llm.base import REDACTED, HttpProvider
from veritas.adapters.llm.gemini import GeminiProvider
from veritas.adapters.llm.ollama import OllamaProvider
from veritas.adapters.llm.openai import OpenAiProvider
from veritas.analysis.remediation.models import Prompt
from veritas.shared.errors import IntegrationError

KEY = "sk-not-a-real-key"

PROVIDER_CLASSES: list[type[HttpProvider]] = [
    OpenAiProvider,
    AnthropicProvider,
    GeminiProvider,
    OllamaProvider,
]

#: One recorded answer per provider, in that provider's own response shape.
ANSWERS: dict[type[HttpProvider], dict[str, object]] = {
    OpenAiProvider: {
        "choices": [{"message": {"content": "the answer"}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20},
    },
    AnthropicProvider: {
        "content": [{"type": "text", "text": "the "}, {"type": "text", "text": "answer"}],
        "usage": {"input_tokens": 100, "output_tokens": 20},
    },
    GeminiProvider: {
        "candidates": [{"content": {"parts": [{"text": "the answer"}]}}],
        "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20},
    },
    OllamaProvider: {
        "message": {"content": "the answer"},
        "prompt_eval_count": 100,
        "eval_count": 20,
    },
}


def prompt() -> Prompt:
    return Prompt(system="you are a documentation editor", user="fix this", version="1")


def build(
    provider: type[HttpProvider],
    transport: RecordingTransport,
    *,
    model: str = "a-model",
    api_key: str = KEY,
) -> HttpProvider:
    return provider(
        api_key=api_key,
        model=model,
        base_url=provider.DEFAULT_BASE_URL,
        transport=transport,
    )


@pytest.mark.parametrize("provider", PROVIDER_CLASSES, ids=lambda cls: cls.PROVIDER.value)
class TestEveryProvider:
    def test_it_reads_the_answer_out_of_its_own_response_shape(self, provider):
        transport = RecordingTransport(response=json_response(ANSWERS[provider]))
        assert build(provider, transport).complete(prompt()).text == "the answer"

    def test_it_reads_the_token_counts(self, provider):
        transport = RecordingTransport(response=json_response(ANSWERS[provider]))
        usage = build(provider, transport).complete(prompt()).usage
        assert (usage.input_tokens, usage.output_tokens) == (100, 20)

    def test_unreported_usage_is_none_rather_than_zero(self, provider):
        transport = RecordingTransport(response=json_response({**_answer_only(provider)}))
        usage = build(provider, transport).complete(prompt()).usage
        assert usage.input_tokens is None
        assert usage.output_tokens is None

    def test_it_posts_json(self, provider):
        transport = RecordingTransport(response=json_response(ANSWERS[provider]))
        build(provider, transport).complete(prompt())
        assert transport.request.method == "POST"
        assert transport.request.headers["Content-Type"] == "application/json"

    def test_it_sends_both_halves_of_the_prompt(self, provider):
        transport = RecordingTransport(response=json_response(ANSWERS[provider]))
        build(provider, transport).complete(prompt())
        body = transport.request.body
        assert body is not None
        assert b"you are a documentation editor" in body
        assert b"fix this" in body

    def test_it_identifies_itself_for_the_generation_record(self, provider):
        built = build(provider, RecordingTransport())
        assert built.identity.name == provider.PROVIDER.value
        assert built.identity.model == "a-model"

    def test_a_rejected_request_becomes_an_integration_error(self, provider):
        transport = RecordingTransport(response=json_response({"error": "nope"}, status=429))
        with pytest.raises(IntegrationError, match="rejected the request"):
            build(provider, transport).complete(prompt())

    def test_a_body_that_is_not_an_object_becomes_an_integration_error(self, provider):
        transport = RecordingTransport(response=json_response(["not", "an", "object"]))
        with pytest.raises(IntegrationError, match="did not return a JSON object"):
            build(provider, transport).complete(prompt())

    def test_an_empty_answer_becomes_an_integration_error(self, provider):
        # An empty completion is indistinguishable from a parse failure one
        # layer up, and "no suggestion" would hide a provider that stopped
        # answering.
        transport = RecordingTransport(response=json_response({}))
        with pytest.raises(IntegrationError, match="empty completion"):
            build(provider, transport).complete(prompt())

    def test_no_failure_ever_carries_the_credential(self, provider):
        # Some providers echo the request back on a 400. Quoting the body is
        # worth doing and is the one field a key could reach.
        transport = RecordingTransport(response=json_response({"error": KEY}, status=401))
        with pytest.raises(IntegrationError) as raised:
            build(provider, transport).complete(prompt())
        assert KEY not in str(raised.value)
        assert REDACTED in str(raised.value.context["detail"])

    def test_it_names_itself_in_a_failure(self, provider):
        transport = RecordingTransport(response=json_response({"error": "nope"}, status=500))
        with pytest.raises(IntegrationError) as raised:
            build(provider, transport).complete(prompt())
        assert raised.value.context["provider"] == provider.PROVIDER.value
        assert raised.value.context["status"] == 500

    def test_it_holds_no_state_between_calls(self, provider):
        transport = RecordingTransport(response=json_response(ANSWERS[provider]))
        built = build(provider, transport)
        built.complete(prompt())
        built.complete(prompt())
        assert transport.requests[0] == transport.requests[1]


def _answer_only(provider: type[HttpProvider]) -> dict[str, object]:
    """Return the recorded answer with every usage field removed."""
    usage_keys = {"usage", "usageMetadata", "prompt_eval_count", "eval_count"}
    return {key: value for key, value in ANSWERS[provider].items() if key not in usage_keys}


class TestOpenAi:
    def test_it_calls_chat_completions(self):
        transport = RecordingTransport(response=json_response(ANSWERS[OpenAiProvider]))
        build(OpenAiProvider, transport).complete(prompt())
        assert transport.request.url == "https://api.openai.com/v1/chat/completions"

    def test_the_credential_travels_as_a_bearer_token(self):
        transport = RecordingTransport(response=json_response(ANSWERS[OpenAiProvider]))
        build(OpenAiProvider, transport).complete(prompt())
        assert transport.request.headers["Authorization"] == f"Bearer {KEY}"

    def test_the_system_instruction_is_a_message(self):
        transport = RecordingTransport(response=json_response(ANSWERS[OpenAiProvider]))
        build(OpenAiProvider, transport).complete(prompt())
        messages = transport.payload()["messages"]
        assert messages == [
            {"role": "system", "content": "you are a documentation editor"},
            {"role": "user", "content": "fix this"},
        ]

    def test_it_asks_for_the_most_likely_answer(self):
        transport = RecordingTransport(response=json_response(ANSWERS[OpenAiProvider]))
        build(OpenAiProvider, transport).complete(prompt())
        assert transport.payload()["temperature"] == 0.0


class TestAnthropic:
    def test_it_calls_the_messages_endpoint(self):
        transport = RecordingTransport(response=json_response(ANSWERS[AnthropicProvider]))
        build(AnthropicProvider, transport).complete(prompt())
        assert transport.request.url == "https://api.anthropic.com/v1/messages"

    def test_it_pins_the_api_version(self):
        transport = RecordingTransport(response=json_response(ANSWERS[AnthropicProvider]))
        build(AnthropicProvider, transport).complete(prompt())
        assert transport.request.headers["anthropic-version"] == ANTHROPIC_API_VERSION

    def test_the_system_instruction_is_a_field_of_its_own(self):
        transport = RecordingTransport(response=json_response(ANSWERS[AnthropicProvider]))
        build(AnthropicProvider, transport).complete(prompt())
        assert transport.payload()["system"] == "you are a documentation editor"

    def test_it_joins_a_multi_part_answer(self):
        transport = RecordingTransport(response=json_response(ANSWERS[AnthropicProvider]))
        assert build(AnthropicProvider, transport).complete(prompt()).text == "the answer"


class TestGemini:
    def test_the_model_is_part_of_the_path_and_is_escaped(self):
        transport = RecordingTransport(response=json_response(ANSWERS[GeminiProvider]))
        build(GeminiProvider, transport, model="models/x y").complete(prompt())
        assert transport.request.url.endswith("/models/models%2Fx%20y:generateContent")

    def test_the_credential_never_reaches_the_query_string(self):
        # A key in a URL is a key in a proxy log and a crash report.
        transport = RecordingTransport(response=json_response(ANSWERS[GeminiProvider]))
        build(GeminiProvider, transport).complete(prompt())
        assert KEY not in transport.request.url
        assert transport.request.headers["x-goog-api-key"] == KEY

    def test_the_system_instruction_is_a_field_of_its_own(self):
        transport = RecordingTransport(response=json_response(ANSWERS[GeminiProvider]))
        build(GeminiProvider, transport).complete(prompt())
        assert transport.payload()["systemInstruction"] == {
            "parts": [{"text": "you are a documentation editor"}]
        }


class TestOllama:
    def test_it_defaults_to_a_local_server_and_needs_no_key(self):
        transport = RecordingTransport(response=json_response(ANSWERS[OllamaProvider]))
        built = build(OllamaProvider, transport, api_key="")
        built.complete(prompt())
        assert transport.request.url == "http://localhost:11434/api/chat"
        assert "Authorization" not in transport.request.headers

    def test_it_asks_for_a_single_document_rather_than_a_stream(self):
        # A streamed body is a sequence of JSON documents, which this transport
        # would read as a malformed answer.
        transport = RecordingTransport(response=json_response(ANSWERS[OllamaProvider]))
        build(OllamaProvider, transport).complete(prompt())
        assert transport.payload()["stream"] is False
