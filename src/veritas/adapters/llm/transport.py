"""One HTTP client for four model providers, built on the standard library.

The decision this module encodes: **no vendor SDK.** Four providers behind four
SDKs is four install extras, four sets of stubs to satisfy ``mypy --strict``, and
four request shapes that can only be exercised by a test with a network. Behind
one JSON transport it is four small functions that build a dictionary and read a
dictionary, every one of them assertable offline. It is the same call
``veritas.adapters.github.client`` made, for the same reason, and it is why
remediation needs no install extra at all.

:data:`Transport` separates building a request from sending one, so what *would*
be sent is assertable without pretending a socket exists.

A credential never reaches an error. :class:`~veritas.shared.errors.VeritasError`
carries a structured context that the logging layer emits as fields, and a
provider is exactly the kind of adapter that would casually put its headers in
one - so failures here name the provider, the status and a truncated body, and
nothing else.

This duplicates the transport shape of the GitHub client rather than sharing one.
Consolidating them means editing a frozen phase 5 module for no behaviour change;
recorded as debt instead, on the same argument as debt item 28.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from veritas.shared.errors import IntegrationError

__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "MAX_ERROR_DETAIL",
    "Request",
    "Response",
    "Transport",
    "encode",
    "urllib_transport",
]

#: How long a completion may take before the request is abandoned. Generous
#: compared with the forge client's: a model answers in seconds, not
#: milliseconds, and a remediation that times out costs a suggestion rather than
#: an analysis.
DEFAULT_TIMEOUT_SECONDS: Final = 60.0

#: How much of a failed response body is quoted back in the error. Enough to see
#: what the provider objected to, bounded so a stack trace stays readable.
MAX_ERROR_DETAIL: Final = 500


@dataclass(frozen=True, slots=True)
class Request:
    """One HTTP call, as data.

    Attributes:
        method: The HTTP verb.
        url: The absolute URL.
        headers: Every header, credential included. Never logged.
        body: The encoded payload, or ``None``.
        timeout_seconds: How long to wait. Carried on the request rather than
            configured on the transport so a caller's timeout survives a
            transport it did not build.
    """

    method: str
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes | None = None
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


@dataclass(frozen=True, slots=True)
class Response:
    """What came back."""

    status: int
    body: bytes = b""

    def json(self) -> object:
        """Return the body parsed as JSON, or ``None`` if it is not JSON.

        Never raises. A provider that answers with an HTML error page is a case
        the caller handles by status, and a decoding exception thrown from here
        would hide which provider produced it.
        """
        if not self.body:
            return None
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    @property
    def ok(self) -> bool:
        """Whether the status is in the 2xx range."""
        return 200 <= self.status < 300  # noqa: PLR2004 - the HTTP success range

    def detail(self) -> str:
        """Return a bounded, printable excerpt of the body, for an error."""
        return self.body[:MAX_ERROR_DETAIL].decode("utf-8", errors="replace")


#: How a request is actually sent. Injected so every provider adapter is
#: exercised against a recorded response with no socket, no key and no rate
#: limit.
Transport = Callable[[Request], Response]


def encode(payload: Mapping[str, Any]) -> bytes:
    """Return ``payload`` as a compact, deterministic JSON body.

    Key order follows insertion order rather than being sorted, so a recorded
    request reads in the order the adapter built it - which is the order the
    provider's own documentation lists.
    """
    return json.dumps(payload).encode("utf-8")


def urllib_transport(request: Request) -> Response:
    """Send ``request`` with the standard library. The default :data:`Transport`.

    Public because it is the reference implementation of the seam: a deployment
    that needs a proxy, a retry policy or a rate-limit backoff wraps this rather
    than reimplementing the request handling underneath it.

    Raises:
        IntegrationError: If the request could not be sent at all. An HTTP error
            status is a :class:`Response`, not an exception - what a 404 means
            differs by provider, and the adapter that knows is the one that gets
            to decide.
    """
    prepared = urllib.request.Request(  # noqa: S310 - the scheme is checked below
        url=request.url,
        method=request.method,
        data=request.body,
        headers=dict(request.headers),
    )
    if prepared.type not in {"https", "http"}:
        raise IntegrationError("The model provider URL is not an HTTP URL", url=request.url)
    try:
        with urllib.request.urlopen(  # noqa: S310
            prepared, timeout=request.timeout_seconds
        ) as answer:
            return Response(status=answer.status, body=answer.read())
    except urllib.error.HTTPError as error:
        return Response(status=error.code, body=error.read())
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise IntegrationError(
            "The model provider could not be reached", url=request.url, reason=str(error)
        ) from None
