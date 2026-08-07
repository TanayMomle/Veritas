"""Veritas - keeping documentation honest.

Veritas does not check whether documentation exists. It verifies whether
documentation is still true: it builds a symbol table from source code, extracts
the assertions that documentation makes about that code, and reports the ones
the code no longer supports.

Layering, enforced by ``tests/test_architecture.py`` rather than by convention -
it parses every module and fails the build on a violation::

    veritas.shared    leaf utilities; imports nothing from veritas
    veritas.core      domain models and ports; imports only veritas.shared
    veritas.analysis  the engine; imports core + shared, never adapters
    veritas.adapters  tree-sitter, git, GitHub, SQLite, LLM providers
    veritas.cli       the command line
    veritas.api       the dashboard's HTTP surface

The reasoning is in ``docs/architecture/overview.md``.
"""

import logging

__all__ = ["__version__"]

#: The one authoritative version string. `pyproject.toml` reads it through
#: hatchling, `web/package.json` restates it for the dashboard bundle, and
#: `CHANGELOG.md` heads its released section with it; `tests/test_release_metadata.py`
#: fails the build if any of the three disagrees. See docs/release.md.
__version__ = "1.0.0"

# A library must not configure logging on import. Entry points call
# veritas.shared.logging.configure_logging(); until then this keeps Python from
# emitting "no handler found" warnings.
logging.getLogger("veritas").addHandler(logging.NullHandler())
