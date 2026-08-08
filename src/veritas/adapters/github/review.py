"""Findings, rendered as pull-request review comments.

Pure functions from a :class:`~veritas.core.models.findings.Finding` to a
comment. Nothing here decides a verdict, a severity or an ordering; every field
is read off the model, and a renderer that computed one would be a second
implementation of the engine that would eventually disagree with it - on exactly
the run where it mattered.

**A comment has four parts and no fifth.** Claim, evidence, reason, verdict. That
is the whole template, and there is no branch in which Veritas writes a sentence
of its own about somebody's code. The reason is the ``because:`` line - the
author's actual edit, taken from the ``SemanticChange`` the diff recorded - and it
appears when there is one and is silently absent when there is not.

**Every comment carries a fingerprint marker.** :attr:`Finding.fingerprint`
excludes line numbers, so a rebase or an unrelated edit above does not change it.
The marker is an HTML comment, invisible in rendered Markdown, and it is the only
thing that makes the publisher idempotent: a comment without one was written by a
human and is never touched.

Markdown rather than the plain text :mod:`veritas.cli.render.text` produces, and
a separate module rather than a shared one, because the adapter layer may not
import ``veritas.cli``. The two share no logic - only a layout, and a layout that
diverges costs nothing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Final

from veritas.core.models.changes import SemanticChange
from veritas.core.models.findings import Evidence, Finding, Verdict
from veritas.shared.text import FINGERPRINT_LENGTH, normalize_whitespace

__all__ = [
    "FINGERPRINT_PATTERN",
    "CommentSurface",
    "ReviewComment",
    "ReviewRenderer",
    "fingerprint_of",
    "marker_for",
    "reachable_line",
]

#: The hidden marker that identifies a Veritas comment and which finding it is
#: about. Written into every comment body; matched to decide whether an existing
#: comment may be updated or must be left alone.
_MARKER: Final = "<!-- veritas:fingerprint:{fingerprint} -->"

#: Recovers a fingerprint from a comment body. Anchored to the exact marker
#: shape, so a body that merely mentions the word never matches, and bounded to
#: the exact digest length: a fingerprint is always ``FINGERPRINT_LENGTH`` hex
#: characters, so accepting any other length only widens what an unrelated
#: comment can be mistaken for.
FINGERPRINT_PATTERN: Final = re.compile(
    rf"<!--\s*veritas:fingerprint:([0-9a-f]{{{FINGERPRINT_LENGTH}}})\s*-->"
)

#: How a verdict is spelled in a comment. Total over the enum, and a lookup
#: rather than a fallback: a verdict added without a label here raises rather
#: than rendering something vague, and a test over every member catches it.
_VERDICT_LABELS: Final[dict[Verdict, str]] = {
    Verdict.VERIFIED_BROKEN: "verified broken",
    Verdict.LIKELY_STALE: "likely stale",
    Verdict.UNVERIFIABLE: "unverifiable",
    Verdict.VERIFIED_CONSISTENT: "verified consistent",
}


def marker_for(fingerprint: str) -> str:
    """Return the hidden marker identifying a comment about ``fingerprint``."""
    return _MARKER.format(fingerprint=fingerprint)


def fingerprint_of(body: str) -> str | None:
    """Return the fingerprint a comment body claims, or ``None`` if it has none.

    ``None`` means a human wrote it. The publisher never edits or deletes such a
    comment, which is the whole reason this function exists rather than a
    heuristic on the author login: an App's own token and a user's token can
    both post, and the body is the only evidence that survives.
    """
    found = FINGERPRINT_PATTERN.search(body)
    return None if found is None else found.group(1)


@dataclass(frozen=True, slots=True)
class ReviewComment:
    """One comment, positioned on one line of one file.

    Attributes:
        path: Repository-relative path, as GitHub expects it in a review.
        line: The line the comment attaches to, in the head revision.
        body: Rendered Markdown, including the fingerprint marker.
        fingerprint: The finding's identity, lifted out so the publisher does
            not have to parse the body it just rendered.
    """

    path: str
    line: int
    body: str
    fingerprint: str


#: Which lines of which files a review comment may be attached to, at the head
#: revision. A file absent from the mapping has no commentable line at all.
CommentSurface = Mapping[PurePosixPath, frozenset[int]]


def reachable_line(finding: Finding, surface: CommentSurface) -> int | None:
    """Return the line a comment about ``finding`` may use, or ``None``.

    A claim spans lines, and a forge accepts a comment only on a line inside a
    hunk. So the first line of the claim that the diff actually touched is used,
    rather than the claim's first line - which is frequently just outside an edit
    that broke it. Where the claim overlaps no hunk at all there is nowhere to
    put a comment, and the finding belongs in the summary.
    """
    lines = surface.get(finding.claim.location.path)
    if not lines:
        return None
    location = finding.claim.location
    end = max(location.end_line or location.start_line, location.start_line)
    within = [line for line in range(location.start_line, end + 1) if line in lines]
    return within[0] if within else None


def _reachable(finding: Finding, surface: CommentSurface | None) -> bool:
    """Return whether a comment about ``finding`` can be placed at all."""
    return surface is None or reachable_line(finding, surface) is not None


@dataclass(frozen=True, slots=True)
class ReviewRenderer:
    """Turns findings into comments. Stateless and pure."""

    def comments(
        self, findings: Iterable[Finding], *, surface: CommentSurface | None = None
    ) -> tuple[ReviewComment, ...]:
        """Return a comment for every finding that can carry one.

        Args:
            findings: The findings to render. Already ordered by the report;
                the order is preserved rather than recomputed.
            surface: Which lines of which files a comment may land on, or
                ``None`` for no restriction. A forge accepts an inline comment
                only inside the pull request's diff, so a finding elsewhere is
                not dropped - it is left for the check-run summary, which has no
                such limit.
        """
        return tuple(
            _comment(finding, surface) for finding in findings if _reachable(finding, surface)
        )


def _comment(finding: Finding, surface: CommentSurface | None) -> ReviewComment:
    """Return the comment for one finding, on a line the forge will accept."""
    location = finding.claim.location
    line = location.start_line if surface is None else reachable_line(finding, surface)
    return ReviewComment(
        path=str(location.path),
        line=line if line is not None else location.start_line,
        body=body_for(finding),
        fingerprint=finding.fingerprint,
    )


def body_for(finding: Finding) -> str:
    """Return the Markdown body of a comment about ``finding``.

    Exposed because the check-run summary renders the same four parts for
    findings that could not be commented on inline, and two renderings of one
    finding is one more than this codebase should have.
    """
    lines = [
        f"**{finding.rule_id}** — {_VERDICT_LABELS[finding.verdict]} · {finding.severity.value}",
        "",
        normalize_whitespace(finding.message),
        "",
        # The documentation verbatim, not a restatement of it. ``raw_text``
        # exists so a finding can quote its source, and the sentence the author
        # has to edit is more use to them than a normalised description of it.
        # The subject is not lost: every message names it.
        f"- **Claim:** {_code(finding.claim.raw_text)}",
        *(f"- **Evidence:** {_evidence(item)}" for item in finding.evidence),
        *(f"- **Reason:** {_reason(change)}" for change in finding.changes),
        "",
        marker_for(finding.fingerprint),
    ]
    return "\n".join(lines)


def _evidence(evidence: Evidence) -> str:
    """Return one citation, in the two-sided form when both sides are known."""
    location = f"`{evidence.location}`"
    if evidence.expected is not None and evidence.actual is not None:
        return (
            f"documented {_code(evidence.expected)}, "
            f"actual {_code(evidence.actual)} at {location}"
        )
    return f"{normalize_whitespace(evidence.summary)} at {location}"


def _reason(change: SemanticChange) -> str:
    """Return the edit that explains a contradiction.

    The same rendering as ``because:`` in the terminal, because it names the
    same fact: the classified change the diff recorded, not a paraphrase of it.
    """
    subject = change.qualified_name
    if change.target is not None:
        subject = f"{subject}.{change.target}"
    return f"{_code(f'{change.kind.value}: {subject}')}{_transition(change)}"


def _transition(change: SemanticChange) -> str:
    """Return `` (before → after)``, with whichever side exists."""
    if change.before is None and change.after is None:
        return ""
    if change.before is None:
        return f" (→ {_code(str(change.after))})"
    if change.after is None:
        return f" ({_code(change.before)} →)"
    return f" ({_code(change.before)} → {_code(change.after)})"


def _code(text: str) -> str:
    """Return ``text`` as an inline code span that cannot be broken out of.

    Documentation is arbitrary text and it is about to be rendered inside a
    comment on a public pull request. A claim containing a backtick would
    otherwise close the span and let the rest be interpreted as Markdown, which
    is a formatting bug at best and a link nobody wrote at worst. The fence is
    grown past the longest run the content holds, which is exactly what
    CommonMark provides code spans for.
    """
    collapsed = normalize_whitespace(text)
    if not collapsed:
        return "*(empty)*"
    longest = max((len(run) for run in re.findall(r"`+", collapsed)), default=0)
    fence = "`" * (longest + 1)
    padding = " " if collapsed.startswith("`") or collapsed.endswith("`") else ""
    return f"{fence}{padding}{collapsed}{padding}{fence}"
