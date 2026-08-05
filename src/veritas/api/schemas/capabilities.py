"""What this deployment can actually do.

The dashboard is capability-driven, and this is the contract that makes it so.
Every optional behaviour is reported with a reason attached, so a surface that
cannot work renders *why* instead of an empty table, a spinner or a stack trace.

The reason matters more than the flag. "History is unavailable" sends a reader
to the issue tracker; "history is in memory only because `VERITAS_DATABASE_URL`
is `memory://`" sends them to the environment.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from pydantic import Field

from veritas.api.schemas.common import Schema

__all__ = ["CapabilitiesOut", "CapabilityOut", "HealthOut"]


class CapabilityOut(Schema):
    """One optional behaviour, and whether this deployment has it."""

    name: str
    available: bool
    detail: str = Field(
        description="Why it is available or not, naming the setting or install "
        "extra that decides it. Always populated, in both states."
    )


class CapabilitiesOut(Schema):
    """Everything the dashboard must not assume."""

    version: str = Field(description="Veritas version.")
    report_schema_version: int = Field(
        description="Shape of the reports this deployment serves. A client that "
        "does not understand it should refuse rather than misread."
    )
    api_version: str = Field(description="Shape of these responses.")
    capabilities: Sequence[CapabilityOut]

    def by_name(self) -> Mapping[str, CapabilityOut]:
        """Return the capabilities keyed by name."""
        return {capability.name: capability for capability in self.capabilities}


class HealthOut(Schema):
    """Whether the service is answering, and what it is.

    Deliberately answerable without touching the store: a health check that
    fails because a database is slow cannot distinguish a slow database from a
    dead process, and a restart is the wrong response to the first.
    """

    status: str = Field(description="`ok` while the process can serve requests.")
    version: str
    report_schema_version: int
    api_version: str
    capabilities: Sequence[CapabilityOut]
