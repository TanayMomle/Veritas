"""Ports: what happens to a finished report.

Two responsibilities, deliberately separate:

* :class:`ReportPublisher` delivers a report to a human - the terminal, a
  pull-request comment, a check run.
* :class:`ReportStore` persists reports so the dashboard can show history and so
  a repeated analysis can tell a new finding from one already reported.

They are split because their failure modes differ. A publish failure is
recoverable and user-visible; a storage failure is an operational fault. Fusing
them would force every publisher to care about durability.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence

from veritas.core.models.analysis import AnalysisReport

__all__ = ["ReportPublisher", "ReportStore"]


class ReportPublisher(ABC):
    """Delivers an analysis report to its audience."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Stable identifier of the destination, used in logs."""

    @abstractmethod
    def publish(self, report: AnalysisReport) -> None:
        """Deliver ``report``.

        Implementations must be idempotent with respect to
        :attr:`~veritas.core.models.findings.Finding.fingerprint`: re-publishing
        a report whose findings were already delivered must update the existing
        output rather than append a duplicate. Pull-request comments are the
        motivating case - a bot that comments again on every push gets muted.

        Raises:
            PublishError: If the destination rejected or could not receive it.
        """


class ReportStore(ABC):
    """Persists analysis reports."""

    @abstractmethod
    def save(self, report: AnalysisReport) -> str:
        """Persist ``report`` and return its storage identifier.

        Raises:
            StorageError: If the report could not be written.
        """

    @abstractmethod
    def get(self, report_id: str) -> AnalysisReport | None:
        """Return the stored report, or ``None`` if no such report exists.

        Raises:
            StorageError: If the store could not be read.
        """

    @abstractmethod
    def list_for_repository(
        self, repository: str, *, limit: int = 50, offset: int = 0
    ) -> Sequence[AnalysisReport]:
        """Return stored reports for ``repository``, newest first.

        Raises:
            StorageError: If the store could not be read.
        """
