"""What every provider adapter has in common, and what each must decide alone.

Four providers differ in five things: the URL, the headers, the request body,
where the answer sits in the response, and where the token counts sit. Everything
else - sending, checking the status, refusing a body that is not a JSON object,
refusing an empty completion, and never putting a credential in an error - is
identical, so it is written once here.

Subclasses are plain classes over a frozen dataclass rather than dataclasses of
their own. They add no state; they add five small methods and two constants,
which is exactly the seam that keeps a new provider a contained change.

**Every request is complete in itself.** There is no client object holding a
session, no conversation id, and no field on this class that survives a call. Two
remediations issued a millisecond apart cannot influence each other, because
there is nowhere for the first to leave anything.

The readers at the bottom are deliberately forgiving about *shape* and strict
about *presence*: a provider that adds a field breaks nothing, and one that
renames the field holding the answer produces an ``IntegrationError`` naming
itself rather than a ``KeyError`` naming a dictionary.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Final

from veritas.adapters.llm.transport import (
    DEFAULT_TIMEOUT_SECONDS,
    Request,
    Response,
    Transport,
    encode,
    urllib_transport,
)
from veritas.analysis.remediation.models import Completion, Prompt, TokenUsage
from veritas.analysis.remediation.provider import LlmProvider, ProviderIdentity, ProviderName
from veritas.shared.errors import IntegrationError

__all__ = [
    "DEFAULT_MAX_OUTPUT_TOKENS",
    "REDACTED",
    "TEMPERATURE",
    "HttpProvider",
    "first_text",
    "read_count",
    "read_mapping",
    "read_sequence",
    "read_text",
]

#: How long an answer may be. A documentation patch plus two sentences; a
#: provider allowed to write for a minute is a provider that will.
DEFAULT_MAX_OUTPUT_TOKENS: Final = 1024

#: What a credential is replaced with if a provider echoes one back.
REDACTED: Final = "***"

#: Every provider is asked for the same thing: the most likely answer, not an
#: interesting one. Fixed here rather than configured, because a temperature is
#: not a deployment preference when the output is a patch a human will read as
#: though it were derived.
TEMPERATURE: Final = 0.0


@dataclass(frozen=True, slots=True)
class HttpProvider(LlmProvider):
    """A provider reached over HTTP with a JSON request and a JSON answer.

    Attributes:
        api_key: The credential. Empty for a provider that needs none; never
            logged, never placed in an error context.
        model: The model identifier, exactly as the provider spells it.
        base_url: The API root, without a trailing slash.
        max_output_tokens: Upper bound on the answer.
        timeout_seconds: How long one completion may take.
        transport: How a request is sent. Defaults to :mod:`urllib.request`.
    """

    #: Which provider this is. Declared here so :attr:`identity` is written once;
    #: supplied by every subclass.
    PROVIDER: ClassVar[ProviderName]
    #: Where the API lives when a deployment names no other root.
    DEFAULT_BASE_URL: ClassVar[str]

    api_key: str = field(repr=False)
    model: str
    base_url: str
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    transport: Transport | None = None

    @property
    def identity(self) -> ProviderIdentity:
        """Which provider and model this is, for the generation record."""
        return ProviderIdentity(name=self.PROVIDER.value, model=self.model)

    def complete(self, prompt: Prompt) -> Completion:
        """Return the model's answer to ``prompt``.

        Raises:
            IntegrationError: If the provider could not be reached, rejected the
                request, or answered in a shape this adapter cannot read.
        """
        send = urllib_transport if self.transport is None else self.transport
        response = send(
            Request(
                method="POST",
                url=self._url(),
                headers=self._headers(),
                body=encode(self._body(prompt)),
                timeout_seconds=self.timeout_seconds,
            )
        )
        payload = self._payload(response)
        text = self._text(payload)
        if not text.strip():
            raise self._failure("returned an empty completion", response.status)
        return Completion(text=text, usage=self._usage(payload))

    def _payload(self, response: Response) -> Mapping[str, Any]:
        """Return the response body as an object, or fail naming the provider."""
        if not response.ok:
            raise self._failure("rejected the request", response.status, response.detail())
        body = response.json()
        if not isinstance(body, dict):
            raise self._failure("did not return a JSON object", response.status, response.detail())
        return body

    def _failure(self, what: str, status: int, detail: str = "") -> IntegrationError:
        """Return the error for a failed call, with no credential in it.

        The body is quoted so a reader can see what the provider objected to, and
        a provider that echoes the request back - some do, on a 400 - would
        otherwise put the key into a log line, an exception message and a crash
        report at once. So it is redacted out of the only field it could reach.
        """
        context: dict[str, object] = {
            "provider": self.PROVIDER.value,
            "model": self.model,
            "status": status,
        }
        if detail:
            context["detail"] = self._redact(detail)
        return IntegrationError(f"The model provider {what}", **context)

    def _redact(self, text: str) -> str:
        """Return ``text`` with the credential removed, if it is in there."""
        return text if not self.api_key else text.replace(self.api_key, REDACTED)

    @abstractmethod
    def _url(self) -> str:
        """Return the absolute URL a completion is requested from."""

    @abstractmethod
    def _headers(self) -> dict[str, str]:
        """Return the headers the request carries, credential included."""

    @abstractmethod
    def _body(self, prompt: Prompt) -> dict[str, Any]:
        """Return the request payload for ``prompt``."""

    @abstractmethod
    def _text(self, payload: Mapping[str, Any]) -> str:
        """Return the answer text, or the empty string if there is none."""

    @abstractmethod
    def _usage(self, payload: Mapping[str, Any]) -> TokenUsage:
        """Return what the provider says the call cost."""


def read_mapping(value: object) -> Mapping[str, Any]:
    """Return ``value`` if it is a JSON object, otherwise an empty one."""
    return value if isinstance(value, dict) else {}


def read_sequence(value: object) -> Sequence[Any]:
    """Return ``value`` if it is a JSON array, otherwise an empty one."""
    return value if isinstance(value, list) else ()


def read_text(value: object) -> str:
    """Return ``value`` if it is a string, otherwise the empty string."""
    return value if isinstance(value, str) else ""


def read_count(value: object) -> int | None:
    """Return ``value`` if it is a plain non-negative integer, else ``None``.

    ``None`` rather than zero: a provider that does not report usage has not
    reported zero tokens, and a metadata record claiming it did would be a
    number somebody could sum.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def first_text(items: Sequence[Any], key: str) -> str:
    """Return the concatenated ``key`` of every object in ``items``.

    Providers return the answer as a list of parts. Joining them rather than
    taking the first is what makes a response that was split across two blocks
    read as one answer instead of a truncated one.
    """
    return "".join(read_text(read_mapping(item).get(key)) for item in items)
