"""Release and benchmark tooling.

Deliberately outside ``src/veritas``. Nothing here ships in the wheel, nothing
here is imported by the product, and nothing in the product imports it - so the
layer rules in ``tests/test_architecture.py`` never have to grow a case for a
package that exists to build and measure Veritas rather than to be Veritas.

The two halves answer different questions:

``tools.release``    is what this repository claims to be, consistent?
``tools.benchmark``  how long does an analysis take on a named machine?

Both are standard library plus, for the benchmark, the installed package it
measures. See ``docs/release.md`` and ``docs/performance.md``.
"""
