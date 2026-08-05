"""The wire contract: stable shapes, versioned apart from the domain models.

Nothing in this package computes anything. Every field is one attribute of a
model the engine already decided, mapped across in
:mod:`veritas.api.mapping` - which is the only module permitted to build one of
these from a domain object.
"""

from veritas.api.schemas.analysis import (
    AnalysisDetailOut,
    AnalysisSummaryOut,
    CountsOut,
    DiagnosticOut,
    StatsOut,
    TargetOut,
)
from veritas.api.schemas.capabilities import CapabilitiesOut, CapabilityOut, HealthOut
from veritas.api.schemas.common import ErrorBody, ErrorOut, LocationOut, Page, Schema
from veritas.api.schemas.findings import (
    ChangeOut,
    ClaimOut,
    EvidenceOut,
    FindingOut,
    FindingRowOut,
    ParameterOut,
    SignatureOut,
    SuggestedFixOut,
)
from veritas.api.schemas.repositories import RepositoryOut
from veritas.api.schemas.statistics import BreakdownOut, StatisticsOut, TrendPointOut

__all__ = [
    "AnalysisDetailOut",
    "AnalysisSummaryOut",
    "BreakdownOut",
    "CapabilitiesOut",
    "CapabilityOut",
    "ChangeOut",
    "ClaimOut",
    "CountsOut",
    "DiagnosticOut",
    "ErrorBody",
    "ErrorOut",
    "EvidenceOut",
    "FindingOut",
    "FindingRowOut",
    "HealthOut",
    "LocationOut",
    "Page",
    "ParameterOut",
    "RepositoryOut",
    "Schema",
    "SignatureOut",
    "StatisticsOut",
    "StatsOut",
    "SuggestedFixOut",
    "TargetOut",
    "TrendPointOut",
]
