"""What a webhook delivery means, expressed as types rather than dictionaries.

A payload from a forge is untrusted input with an enormous surface. Everything
below narrows it to the six fields Veritas actually needs, once, at the edge - so
no later module indexes a raw dictionary and no later module has to decide what a
missing key means.

**A delivery has three outcomes, and none of them is an exception.** It is
accepted, it is ignored because it is not about a pull request Veritas analyses,
or it is rejected because it did not come from GitHub or did not parse. A caller
mapping those to HTTP statuses needs a value, not a ``try``: an ignored delivery
is a successful request, and treating it as an error is how a webhook endpoint
ends up with a red graph and a disabled integration.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from veritas.shared.errors import DomainValidationError

__all__ = [
    "ANALYSED_ACTIONS",
    "Accepted",
    "Ignored",
    "PullRequestTarget",
    "ReceiveResult",
    "Rejected",
]

#: Pull-request actions that change the code under review and therefore need a
#: fresh analysis. ``ready_for_review`` is included because a draft is skipped:
#: without it, a pull request drafted before its first push would never be
#: analysed at all. Every other action - ``labeled``, ``assigned``, ``edited``,
#: ``closed`` - leaves the head commit alone, and re-analysing on one would
#: rewrite comments nobody asked to see again.
ANALYSED_ACTIONS: Final[frozenset[str]] = frozenset(
    {"opened", "reopened", "ready_for_review", "synchronize"}
)


class IgnoreReason(StrEnum):
    """Why a well-formed delivery was not analysed."""

    #: The event type is not one Veritas acts on.
    UNSUPPORTED_EVENT = "unsupported_event"
    #: A pull-request event whose action does not change the code.
    UNSUPPORTED_ACTION = "unsupported_action"
    #: The pull request is a draft; its author has not asked for review yet.
    DRAFT = "draft"
    #: The pull request is closed, so a review comment would land on history.
    CLOSED = "closed"


@dataclass(frozen=True, slots=True)
class PullRequestTarget:
    """The pull request an analysis will run against.

    Attributes:
        repository: ``owner/name``, exactly as GitHub spells it. This is what a
            report is attributed to, which is the identity debt item 20 said a
            forge would eventually supply.
        number: The pull request number, for the API paths that need it.
        base_sha: The commit the pull request is merging into. The analysis
            compares against this; it is never a source of claims.
        head_sha: The commit under review. Documentation is read here, the
            symbol table is built here, and every verdict rests on it.
        installation_id: Which GitHub App installation delivered this, or
            ``None`` for a delivery that carried no installation - a webhook
            configured on a repository directly rather than through an App.
    """

    repository: str
    number: int
    base_sha: str
    head_sha: str
    installation_id: int | None = None

    def __post_init__(self) -> None:
        if self.repository.count("/") != 1 or not all(self.repository.split("/")):
            raise DomainValidationError(
                "Repository must be owner/name", repository=self.repository
            )
        if self.number <= 0:
            raise DomainValidationError("Pull request number must be positive", number=self.number)
        for name, sha in (("base_sha", self.base_sha), ("head_sha", self.head_sha)):
            if not sha.strip():
                raise DomainValidationError("Revision must not be empty", field_name=name)

    @property
    def owner(self) -> str:
        """The account the repository belongs to."""
        return self.repository.split("/", 1)[0]

    @property
    def name(self) -> str:
        """The repository's own name, without the owner."""
        return self.repository.split("/", 1)[1]

    def __str__(self) -> str:
        return f"{self.repository}#{self.number} ({self.base_sha}..{self.head_sha})"


@dataclass(frozen=True, slots=True)
class Accepted:
    """The delivery describes a pull request that should be analysed."""

    target: PullRequestTarget


@dataclass(frozen=True, slots=True)
class Ignored:
    """The delivery was genuine and is not Veritas' business."""

    reason: IgnoreReason
    detail: str = ""


@dataclass(frozen=True, slots=True)
class Rejected:
    """The delivery did not come from GitHub, or did not parse.

    Attributes:
        reason: What was wrong, in terms safe to return to an unauthenticated
            caller. Never quotes the payload or the expected signature.
    """

    reason: str


#: The three things a delivery can be. Matched on by the caller that owns the
#: HTTP status codes, which is deliberately not this layer.
ReceiveResult = Accepted | Ignored | Rejected
