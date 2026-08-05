"""HTTP routers: parameters in, mapped models out.

Each module parses a request, asks the store or a pure query function for an
answer, and maps it. None of them decides anything about documentation, and an
architecture test proves none of them can - the verification, code intelligence
and claim-extraction engines are unimportable from this layer.
"""

from veritas.api.routers import analyses, capabilities, findings, repositories, statistics

__all__ = ["ROUTERS", "analyses", "capabilities", "findings", "repositories", "statistics"]

#: Mounted in this order, which is the order the OpenAPI document lists them and
#: therefore the order a reader of the generated client meets them.
ROUTERS = (
    capabilities.router,
    repositories.router,
    analyses.router,
    findings.router,
    statistics.router,
)
