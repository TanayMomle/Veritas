"""A repository in one file: everything the Python adapter has to see.

This is the *head* revision of the golden pair. Every edit against
``kitchen_sink.py`` is deliberate: most produce exactly one classified change,
and two of them - the reordered keyword-only parameters of ``render`` and the
new comment inside ``encode`` - must produce none at all. Both files are parsed
under the same repository path, which is what makes the comparison meaningful.
"""

from __future__ import annotations

import json as _json
from collections.abc import Iterator

from webframework import app

DEFAULT_TIMEOUT: int = 60
RETRY_BUDGET = 3
GREETING = "héllo wörld"
DESCRIPTION: str
MAX_BODY_BYTES = 1024


class Client:
    """A documented client."""

    retries = RETRY_BUDGET

    def __init__(self, base_url: str, /, timeout: float = DEFAULT_TIMEOUT) -> None:
        """Store the connection settings."""
        self._base_url = base_url
        self._timeout = timeout

    @property
    def base_url(self) -> str:
        return self._base_url.rstrip("/")

    async def fetch(self, url: str, *, timeout_s: int = 60, retries: int = 3) -> bytes:
        """Fetch ``url`` and return the raw body."""
        return b""

    def _sign(self, payload: bytes, *, algorithm: str = "sha256") -> bytes:
        return payload

    class Options:
        """Nested options."""

        verify = False


def paginate(size: int, items: Iterator[str]) -> Iterator[str]:
    """Yield ``items`` in batches of ``size``."""
    yield from items


def render(*, height: int = 24, width: int = 80) -> str:
    return f"{width}x{height}"


def configure(name: str, *, value: str) -> None:
    globals()[name] = value


def shout(word: str) -> str:
    f"deliberately not a docstring: {word}"
    return word.upper()


def pattern() -> bytes:
    r"""Return a pattern matching ``\d+``."""
    return r"\d+"


feature_flag = True


def serialize(value: object) -> str:
    return _json.dumps(value)


@app.get("/v1/users")
async def list_users(limit: int = 25) -> list[str]:
    """List the users."""
    return []


@app.route("/v1/legacy", methods=["POST"])
def legacy(payload: bytes) -> bytes:
    return payload


try:
    from _speedups import encode
except ImportError:

    def encode(value: str) -> bytes:
        """Encode ``value`` for transport."""
        # Falls back to the standard library when the extension is absent.
        return value.encode()


def _private_helper() -> None:
    pass
