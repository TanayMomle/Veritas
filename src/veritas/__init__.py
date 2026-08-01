"""Veritas - keeping documentation honest.

Veritas does not check whether documentation exists. It verifies whether
documentation is still true: it builds a symbol table from source code, extracts
the assertions that documentation makes about that code, and reports the ones
the code no longer supports.

Layering (enforced by review, and by the import rules in
``docs/architecture/overview.md``)::

    veritas.shared    leaf utilities; imports nothing from veritas
    veritas.core      domain models and ports; imports only veritas.shared
    veritas.analysis  the engine; imports core + shared, never adapters
    veritas.adapters  tree-sitter, GitHub, SQLite, LLM providers
    veritas.cli       the first production interface to the engine
"""

import logging

__all__ = ["__version__"]

__version__ = "0.1.0"

# A library must not configure logging on import. Entry points call
# veritas.shared.logging.configure_logging(); until then this keeps Python from
# emitting "no handler found" warnings.
logging.getLogger("veritas").addHandler(logging.NullHandler())
