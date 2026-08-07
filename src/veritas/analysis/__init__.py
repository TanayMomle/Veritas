"""The analysis engine.

Everything Veritas actually reasons with lives here: building a symbol table
from a revision, comparing two revisions, extracting claims, and deciding
verdicts. The layer depends on :mod:`veritas.core` and :mod:`veritas.shared`
and on nothing else - in particular it never imports an adapter, so it has no
idea whether its symbols came from tree-sitter, a fixture or a test.

Implementations arrive by injection from a composition root: the caller builds
the adapters and hands them in. That is what makes an end-to-end analysis
runnable inside a unit test.
"""

from veritas.analysis import code, docs, remediation, verification
from veritas.analysis.diagnostics import Diagnostic, DiagnosticCode

__all__ = ["Diagnostic", "DiagnosticCode", "code", "docs", "remediation", "verification"]
