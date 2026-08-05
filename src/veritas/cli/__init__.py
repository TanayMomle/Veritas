"""The command line: Veritas' first production interface.

Not a debug tool. ``docs/adr/0002-hexagonal-architecture.md`` builds it before
the GitHub App because it is the entry point that needs no infrastructure at all
- no webhook, no database, no forge - which makes it the fastest feedback loop on
the engine and the surface that forces
:class:`~veritas.core.models.AnalysisReport` to be complete on its own.

Everything here is interface. The layer composes adapters, runs the pipeline,
renders what came back and chooses an exit code; it decides nothing about
documentation and derives no field of a finding. Its dependencies are the
standard library and Veritas - a CLI framework would be the first crack in the
zero-dependency promise of ``docs/adr/0003-optional-embeddings.md``.
"""

from veritas.cli.exits import ExitCode
from veritas.cli.main import main, run

__all__ = ["ExitCode", "main", "run"]
