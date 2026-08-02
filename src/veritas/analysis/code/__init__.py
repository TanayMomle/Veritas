"""Code intelligence: a repository becomes a symbol table, two become a diff.

The pipeline this package implements is the first two stages of
``docs/architecture/overview.md``::

    SourceProvider + LanguageAdapter -> SymbolIndexer -> SymbolTable
    SymbolTable x SymbolTable        -> SemanticDiffer -> ChangeSet

Both stages are deterministic and total: the same revision always produces the
same table, and anything that could not be indexed is reported as a
:class:`~veritas.analysis.diagnostics.Diagnostic` rather than skipped in silence.
"""

from veritas.analysis.code.differ import SemanticDiffer
from veritas.analysis.code.indexer import IndexResult, SymbolIndexer
from veritas.analysis.code.registry import LanguageRegistry
from veritas.analysis.code.signature_diff import diff_signatures

__all__ = [
    "IndexResult",
    "LanguageRegistry",
    "SemanticDiffer",
    "SymbolIndexer",
    "diff_signatures",
]
