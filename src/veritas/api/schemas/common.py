"""Shapes shared by every response.

These are **data transfer objects, not domain models**. The distinction is the
point of the module: a domain model changes when Veritas learns something new
about documentation, and a browser that was open at the time should not break.
Every field here is one attribute of a model the engine already decided - no
verdict, severity, count, ordering or fingerprint is computed on this side of the
boundary - but the *shape* is versioned separately and may lag the models
deliberately.

Every model forbids unknown fields and is frozen. A response object that could
be mutated after construction is a response that can disagree with the analysis
it came from.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ErrorBody", "ErrorOut", "LocationOut", "Page", "Schema"]


class Schema(BaseModel):
    """Base for every response model."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class LocationOut(Schema):
    """A place in the repository, and how it is written in a report."""

    path: str = Field(description="Repository-relative POSIX path.")
    start_line: int = Field(description="1-indexed first line, inclusive.")
    end_line: int = Field(description="1-indexed last line, inclusive.")
    start_column: int | None = Field(default=None, description="0-indexed, when known.")
    end_column: int | None = Field(default=None, description="0-indexed, when known.")
    label: str = Field(
        description="How a report renders this location, such as `README.md:42`. "
        "Sent rather than re-assembled so the dashboard and the CLI cite alike."
    )


class Page[T](Schema):
    """One window onto an ordered result set.

    ``total`` counts the whole set. A reader that cannot see how much it is not
    being shown cannot tell an empty page from an empty store.
    """

    items: Sequence[T]
    total: int
    limit: int
    offset: int
    has_more: bool

    @classmethod
    def of(cls, items: Sequence[T], *, total: int, limit: int, offset: int) -> Page[T]:
        """Return a page over ``items``."""
        return cls(
            items=list(items),
            total=total,
            limit=limit,
            offset=offset,
            has_more=offset + len(items) < total,
        )


class ErrorBody(Schema):
    """Why a request could not be answered."""

    code: str = Field(description="Stable machine-readable reason.")
    message: str = Field(description="Human-readable detail, safe to display.")
    context: Mapping[str, Any] = Field(
        default_factory=dict,
        description="Structured detail from the underlying error. Never secrets.",
    )


class ErrorOut(Schema):
    """The body of every failed response."""

    error: ErrorBody
