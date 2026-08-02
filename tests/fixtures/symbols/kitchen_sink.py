"""A repository in one file: everything the Python adapter has to see.

This is the *base* revision of the golden pair. ``kitchen_sink_after.py`` is the
same file after a plausible pull request, and the two snapshots beside them
record exactly what the adapter extracts and exactly how the differ compares
them. Neither file is imported or executed - names such as ``app`` are never
defined, deliberately, because parsing must never depend on being able to.
"""

from __future__ import annotations

import json as _json
from collections.abc import Iterator

from webframework import app

DEFAULT_TIMEOUT: int = 30
RETRY_BUDGET = 3
GREETING = "héllo wörld"
_INTERNAL_FLAG = False
DESCRIPTION: str


class Client:
    """A documented client."""

    retries = RETRY_BUDGET

    def __init__(self, base_url: str, /, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Store the connection settings."""
        self._base_url = base_url
        self._timeout = timeout

    @property
    def base_url(self) -> str:
        return self._base_url

    async def fetch(self, url: str, *, timeout: int = 30, retries: int = 3) -> bytes:
        """Fetch ``url`` and return the raw body."""
        return b""

    def _sign(self, payload: bytes) -> bytes:
        return payload

    class Options:
        """Nested options."""

        verify = True


def paginate(items: Iterator[str], size: int) -> Iterator[str]:
    """Yield ``items`` in batches."""
    yield from items


def render(*, width: int = 80, height: int = 24) -> str:
    return f"{width}x{height}"


def configure(name: str, value: str) -> None:
    globals()[name] = value


def shout(word: str, times: int = 1) -> str:
    f"deliberately not a docstring: {word}"
    return word.upper() * times


def pattern() -> str:
    r"""Return a pattern matching ``\d+``."""
    return r"\d+"


def feature_flag() -> bool:
    return True


def to_json(value: object) -> str:
    return _json.dumps(value)


@app.get("/v1/users")
async def list_users(limit: int = 10) -> list[str]:
    """List the users."""
    return []


@app.route("/v1/legacy", methods=["POST", "PUT"])
def legacy(payload: bytes) -> bytes:
    return payload


try:
    from _speedups import encode
except ImportError:

    def encode(value: str) -> bytes:
        """Encode ``value`` for transport."""
        return value.encode()


def _private_helper() -> None:
    pass
