"""What a repository looks like on the wire.

A repository is not a stored entity in Veritas - there is no registry, no
onboarding and no settings. It is a name that at least one analysis was filed
under, which is why this shape is a summary of analyses rather than a record of
its own.
"""

from __future__ import annotations

from pydantic import Field

from veritas.api.schemas.analysis import AnalysisSummaryOut
from veritas.api.schemas.common import Schema

__all__ = ["RepositoryOut"]


class RepositoryOut(Schema):
    """One repository the store has seen."""

    repository: str
    analysis_count: int
    latest: AnalysisSummaryOut = Field(
        description="The most recent analysis. Always present: a repository is "
        "known because it has one."
    )
