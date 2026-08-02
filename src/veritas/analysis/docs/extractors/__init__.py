"""The extractors: one rule family each.

Splitting them by *what kind of evidence they read* rather than by what kind of
claim they produce is deliberate. Code constructs and prose constructs fail in
opposite directions - code is exact and rare, prose is plentiful and ambiguous -
so keeping them apart means the conservative rules in one cannot be quietly
loosened to help the other.
"""

from veritas.analysis.docs.extractors.base import MarkdownExtractor
from veritas.analysis.docs.extractors.code import MarkdownCodeExtractor
from veritas.analysis.docs.extractors.docstrings import DocstringExtractor
from veritas.analysis.docs.extractors.prose import MarkdownProseExtractor

__all__ = [
    "DocstringExtractor",
    "MarkdownCodeExtractor",
    "MarkdownExtractor",
    "MarkdownProseExtractor",
]
