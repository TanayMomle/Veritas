"""Ports: the abstract boundaries between the engine and everything else.

Each port is an abstract base class the domain depends on and an outer layer
implements. Defining them before their implementations is what lets the
verification engine be built and tested against a hand-written symbol table,
with no parser, no network and no database - and what keeps a change of
persistence or a change of forge from reaching the engine at all.

Dependency direction is one-way and non-negotiable: adapters import ports;
ports never import adapters.
"""

from veritas.core.ports.extraction import ClaimExtractor
from veritas.core.ports.language import LanguageAdapter
from veritas.core.ports.remediation import FixGenerator
from veritas.core.ports.reporting import ReportPublisher, ReportStore
from veritas.core.ports.source import SourceProvider
from veritas.core.ports.verification import ClaimVerifier

__all__ = [
    "ClaimExtractor",
    "ClaimVerifier",
    "FixGenerator",
    "LanguageAdapter",
    "ReportPublisher",
    "ReportStore",
    "SourceProvider",
]
