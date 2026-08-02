"""Parsing adapters: source text in, :class:`~veritas.core.models.Symbol` out.

Requires the ``parsing`` extra::

    pip install "veritas[parsing]"

The tree-sitter dependency is confined to :mod:`veritas.adapters.parsing.treesitter`
and :mod:`veritas.adapters.parsing.nodes`; every language package above them
works in terms of those two modules, so a grammar-API change is a change to two
files rather than to every extractor.
"""

from veritas.adapters.parsing.python import PythonAdapter, PythonDocstringSource, collect_imports

__all__ = ["PythonAdapter", "PythonDocstringSource", "collect_imports"]
