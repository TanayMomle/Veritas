"""Reading a model's answer, strictly, and refusing everything else.

This is the boundary where untrusted text stops being untrusted, so it is total
and it is unforgiving: every failure returns ``None``. Nothing here repairs a
malformed answer, infers a missing block, or falls back to "the whole reply is
probably the replacement". A suggestion that was assembled out of a guess is
worse than no suggestion, because a reviewer cannot tell the two apart.

Three blocks, each exactly once. Delimiters rather than fenced code, because the
documentation being rewritten routinely contains fences and a parser that could
be closed early by its own payload is a parser that produces truncated patches.

The one thing that is *not* strict is politeness. A model that prefixes "Sure,
here is the correction" has still answered correctly; text outside the blocks is
ignored rather than treated as a failure. What is inside them is taken verbatim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from veritas.analysis.remediation.templates import UNABLE
from veritas.shared.text import normalize_whitespace

__all__ = ["MAX_COMMIT_SUBJECT", "DraftedPatch", "parse_completion"]

#: The longest commit subject accepted. A model that returns a paragraph here has
#: ignored the format, and the whole answer is suspect - so this rejects rather
#: than truncating, which would put words in the author's commit that nobody
#: wrote.
MAX_COMMIT_SUBJECT: Final = 100

_REPLACEMENT: Final = "replacement"
_EXPLANATION: Final = "explanation"
_COMMIT: Final = "commit"


@dataclass(frozen=True, slots=True)
class DraftedPatch:
    """What a well-formed answer contained, before it is checked against the code.

    Deliberately not a :class:`~veritas.core.models.findings.SuggestedFix`: this
    is text a model produced, and it becomes a fix only after the service has
    confirmed it replaces the claim it was asked about.
    """

    replacement: str
    explanation: str
    commit_message: str


def parse_completion(text: str) -> DraftedPatch | None:
    """Return the drafted patch ``text`` contains, or ``None``.

    ``None`` covers every way an answer can fail to be one: the model declined,
    a block is missing, a block appears twice, a block is empty, or the commit
    subject is not a subject. The caller treats all of them identically, which
    is why they are one return value rather than an exception hierarchy.
    """
    if normalize_whitespace(text).upper() == UNABLE:
        return None
    replacement = _block(text, _REPLACEMENT)
    explanation = _block(text, _EXPLANATION)
    commit = _block(text, _COMMIT)
    if replacement is None or explanation is None or commit is None:
        return None

    replacement = replacement.strip("\n")
    explanation = normalize_whitespace(explanation)
    subject = normalize_whitespace(commit)
    if not replacement.strip() or not explanation or not subject:
        return None
    if len(subject) > MAX_COMMIT_SUBJECT:
        return None
    return DraftedPatch(replacement=replacement, explanation=explanation, commit_message=subject)


def _block(text: str, name: str) -> str | None:
    """Return the contents of ``<name>…</name>``, or ``None`` unless there is one.

    Exactly one opening and one closing delimiter is required. Two of either
    means the payload contained a delimiter of its own, and the boundary between
    the model's answer and the repository's text is no longer decidable - which
    is precisely the case where guessing is expensive.
    """
    if text.count(f"<{name}>") != 1 or text.count(f"</{name}>") != 1:
        return None
    found = re.search(rf"<{name}>(.*?)</{name}>", text, re.DOTALL)
    return None if found is None else found.group(1)
