"""The benchmark harness.

Veritas' technical debt register has said "measure first" since phase 2 (items
7, 29, 35 and 46). This package is the measurement, and it is deliberately not
an optimisation: nothing in the product changed because of a number produced
here, and a number produced here is evidence about **one machine on one day**,
never a promise about anybody else's.

Three modules, one job each:

``corpora``   deterministic synthetic repositories, so a result is reproducible
``harness``   timing, repetition, statistics, and the environment they were taken in
``runner``    the three workloads, and what each of them is evidence about
``report``    JSON for a machine, Markdown for ``docs/benchmarks/``

Run it with ``python -m tools.benchmark``. Methodology, and the results taken so
far, are in ``docs/performance.md``.
"""
