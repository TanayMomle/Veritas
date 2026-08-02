"""The Python language adapter.

Python first, and deliberately deep: a shallow adapter for five languages
produces shallow findings in all five. What this package extracts is exactly
what a reader of the source can verify by looking - names, signatures,
decorators, docstrings and bound values, all as source text, never evaluated.
"""

from veritas.adapters.parsing.python.adapter import PythonAdapter
from veritas.adapters.parsing.python.docstrings import PythonDocstringSource
from veritas.adapters.parsing.python.imports import collect_imports

__all__ = ["PythonAdapter", "PythonDocstringSource", "collect_imports"]
