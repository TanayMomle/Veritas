"""Text normalisation shared by extraction, verification and reporting.

These helpers are small, but they must be shared: if the claim extractor and the
verifier normalise a symbol reference differently, ``client.fetch()`` written in
a README will silently fail to match ``client.fetch`` in the symbol table, and
Veritas reports nothing. Normalisation is part of the contract between layers,
not an implementation detail of either.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from typing import Final

__all__ = [
    "FINGERPRINT_LENGTH",
    "MAX_FINGERPRINT_LENGTH",
    "normalize_symbol_reference",
    "normalize_whitespace",
    "stable_fingerprint",
    "truncate",
]

FINGERPRINT_LENGTH: Final = 16
#: SHA-256 rendered as hex is 64 characters; a longer request is a caller bug.
MAX_FINGERPRINT_LENGTH: Final = 64

_WHITESPACE = re.compile(r"\s+")
# Markdown emphasis and quoting characters that wrap a symbol name. Underscore
# is deliberately absent: `_private` and `__init__` carry meaning in Python, and
# stripping it would silently rewrite them into different symbols. Asterisk is
# present, which also folds `*args`/`**kwargs` onto their parameter names.
_WRAPPING_CHARS: Final = "`'\"* \t\r\n"
_TRAILING_PUNCTUATION: Final = ".,;:!?)"
_SELF_PREFIXES: Final[tuple[str, ...]] = ("self.", "cls.")
_SYMBOL_REFERENCE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")

# Field separator used when hashing composite keys. Chosen because it cannot
# appear in any of the inputs (paths, identifiers, rule ids), so two different
# tuples of parts can never hash to the same digest by concatenation.
_HASH_SEPARATOR: Final = "\x1f"


def normalize_whitespace(text: str) -> str:
    """Collapse all runs of whitespace to single spaces and strip the ends."""
    return _WHITESPACE.sub(" ", text).strip()


def normalize_symbol_reference(reference: str) -> str:
    """Reduce a symbol as written in prose to a bare dotted name.

    Handles the shapes documentation actually uses::

        `client.fetch()`   -> client.fetch
        **Config.timeout** -> Config.timeout
        @app.route         -> app.route
        self.close(),      -> close

    Returns an empty string when nothing resembling a dotted identifier remains,
    which callers must treat as "not a symbol reference" rather than as a match.
    """
    candidate = normalize_whitespace(reference).strip(_WRAPPING_CHARS)

    # Drop an argument list, a subscript, or anything following them.
    for opener in ("(", "["):
        head, separator, _ = candidate.partition(opener)
        if separator:
            candidate = head

    candidate = candidate.strip().strip(_TRAILING_PUNCTUATION).strip()
    candidate = candidate.lstrip("@")

    for prefix in _SELF_PREFIXES:
        if candidate.startswith(prefix):
            candidate = candidate[len(prefix) :]

    candidate = candidate.strip(_WRAPPING_CHARS).strip(_TRAILING_PUNCTUATION)
    return candidate if _SYMBOL_REFERENCE.match(candidate) else ""


def stable_fingerprint(parts: Iterable[str], *, length: int = FINGERPRINT_LENGTH) -> str:
    """Return a deterministic short digest over ``parts``.

    Used for finding identity. Stability across runs is the requirement: it is
    what lets Veritas recognise that a finding on the third push of a pull
    request is the same finding it already reported on the first, instead of
    posting a duplicate comment.
    """
    if not 1 <= length <= MAX_FINGERPRINT_LENGTH:
        raise ValueError(
            f"Fingerprint length must be between 1 and {MAX_FINGERPRINT_LENGTH} characters"
        )
    digest = hashlib.sha256(_HASH_SEPARATOR.join(parts).encode("utf-8"))
    return digest.hexdigest()[:length]


def truncate(text: str, limit: int, *, suffix: str = "...") -> str:
    """Shorten ``text`` to ``limit`` characters, appending ``suffix`` if cut."""
    if limit < len(suffix):
        raise ValueError("Truncation limit must leave room for the suffix")
    if len(text) <= limit:
        return text
    return text[: limit - len(suffix)] + suffix
