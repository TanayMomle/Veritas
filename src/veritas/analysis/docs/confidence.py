"""Deterministic confidence bands for extraction.

Confidence answers one question and only one: *how sure is the extractor that it
read the documentation correctly?* It never expresses how likely the
documentation is to be wrong - that is a question about the code, and it is
answered by verification against the symbol table.

Two consequences follow, and both are load-bearing:

* **There are three bands, not a continuum.** A score computed from weighted
  signals cannot be defended in review, and it invites tuning. A band is a
  statement about which *class of evidence* the extractor had, and every rule
  declares which class it is in.
* **Resolution never influences a band.** Whether a claim's subject exists in
  the symbol table is evidence about the world, not about reading. Folding it in
  would smuggle a verdict into extraction, which is exactly the boundary
  ``docs/adr/0001-deterministic-verification.md`` draws.

There is deliberately no band below :data:`MODERATE`. A reading less certain
than "a fixed pattern matched, and both operands were written as code" is not
extracted at all: under ADR 0001 a missed claim costs a stale sentence, and an
invented one costs the tool.
"""

from __future__ import annotations

from typing import Final

__all__ = ["CERTAIN", "CONFIDENCE_BANDS", "MODERATE", "STRONG", "weakened"]

#: The claim is a parse of a code construct - a Python expression read by
#: :mod:`ast`, a docstring section header, a table cell, a route literal.
#: Nothing was inferred about which words mean what.
CERTAIN: Final = 1.0

#: The claim rests on a code construct plus one lexical judgement, such as
#: treating an inline code span that spells a dotted name as a symbol reference.
STRONG: Final = 0.9

#: The claim rests on a fixed prose pattern whose operands were both written as
#: code spans, or on a subject inherited from an enclosing heading rather than
#: named by the construct itself.
MODERATE: Final = 0.75

#: Every value an extracted claim may carry. Asserted by the test suite, so a
#: rule that invents a score fails the build rather than shipping.
CONFIDENCE_BANDS: Final[frozenset[float]] = frozenset({CERTAIN, STRONG, MODERATE})

_WEAKER: Final[dict[float, float]] = {CERTAIN: STRONG, STRONG: MODERATE, MODERATE: MODERATE}


def weakened(band: float) -> float:
    """Return the band one step below ``band``.

    Used where a construct is read with certainty but its *subject* was taken
    from somewhere else - a parameter table under a heading, say. The reading is
    exact; the attribution is one inference weaker, and the band should say so.

    ``MODERATE`` weakens to itself: there is nothing below it that is still
    worth extracting.

    Raises:
        ValueError: If ``band`` is not one of the declared bands.
    """
    try:
        return _WEAKER[band]
    except KeyError:
        raise ValueError(f"{band!r} is not a declared confidence band") from None
