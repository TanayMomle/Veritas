# ADR 0004 — The symbol table asserts only what it can defend, and reports every gap

- **Status:** Accepted
- **Date:** 2026-08-01
- **Related:** [0001](0001-deterministic-verification.md), [0002](0002-hexagonal-architecture.md)

## Context

Phase 1 builds the oracle every later verdict is measured against. Two
properties of the input make that harder than "run a parser over the tree".

**A parser is lenient where a compiler is not.** Tree-sitter returns a tree for
input Python would refuse to compile, and it returns one for a file half-written
by an editor mid-save. The symbols salvaged from that tree are exactly the ones
nobody can defend.

**A diff is ambiguous where a rule needs certainty.** Two revisions of a
repository do not record what the author *did*; they record what the files now
say. `timeout` gone and `timeout_s` arrived is consistent with a rename, and
equally consistent with one parameter being dropped while an unrelated one was
added. A verification rule that cites "renamed" gets a defensible explanation
when the pairing is right and an indefensible one when it is wrong.

There is a third force, and it is the one that decides the shape. Under
[ADR 0001](0001-deterministic-verification.md) a false positive costs more than
a missed finding. But a *silently* missed finding costs more than either: zero
findings for a file is indistinguishable from a file whose documentation is
honest, so a run that quietly skipped a third of the repository still reports
"all clear" — and nothing in the output says otherwise.

## Decision

The symbol table promises four things.

**1. A file with a syntax error is not indexed at all.** Partial recovery is
refused. The file is counted in `AnalysisStats.parse_failures` and named in a
`PARSE_FAILED` diagnostic. The same applies to a file that parses but declares
something Python itself rejects, such as a duplicate parameter name: the
declaration cannot be turned into a legal `Signature`, so the file fails rather
than the declaration disappearing.

**2. Conditional declarations are indexed; function bodies are not.** `if`,
`try` and `with` do not open a scope in Python, and the definition inside an
`except ImportError` is a real part of the module's surface — skipping it would
report a documented symbol as missing when it is merely conditional. A nested
`def` inside a function is not indexed: it is implementation, no documentation
refers to it, and the enclosing body hash already records that it changed.

**3. A rename is recognised only when there is exactly one candidate.** For a
symbol: same enclosing scope, same kind, identical body hash, and exactly one
departure and one arrival sharing them. For a parameter: exactly one removed and
one added, at the same position and of the same kind. Anything less certain is
reported as a removal *and* an addition — weaker information, never wrong
information. Consequently a renamed class is not detected as one (classes carry
no body hash), and a rename that also rewrites the body is not either.

**4. Nothing that reduces coverage is dropped in silence.** Every file skipped,
unreadable, oversized or unparseable, and every qualified name claimed twice,
produces a `Diagnostic` carrying a code, a message and a location. Diagnostics
are not findings — they make no claim about documentation — and they are ordered
deterministically so two runs of the same revision produce the same list.

A corollary runs through all four: **what the `ChangeKind` vocabulary cannot
express is not approximated.** A function becoming `async` has no kind, so it
produces no change. That is a gap, it is written down, and it shows up as a
missing finding rather than as a wrong one.

## Consequences

**Good**

- Every symbol in the table came from a file that Python itself would accept.
- A rename in a finding's `because:` line is nearly always the author's actual
  edit, which is what makes the explanation checkable in review.
- "Zero findings" is now falsifiable: the diagnostics say what was not looked at.
- Determinism is testable end to end, and is tested — two golden snapshots pin
  extraction and comparison against a fixture pair.

**Bad, and accepted**

- **Recall is lower than it could be.** One syntax error costs a whole file's
  symbols. A rename combined with a body edit is reported as two unrelated
  changes. A class rename is never recognised.
- **A parameter rename can still be a coincidence.** Position and kind make it
  unlikely, not impossible. This is why a rename is only ever the explanation
  attached to a finding, never the finding itself.
- **Diagnostics are a new surface to keep quiet.** A noisy diagnostic list is
  its own kind of ignored output, and nothing yet suppresses the common cases.
- **Where a diagnostic is delivered is still open.** `AnalysisReport` has no
  channel for one, so today they end at `IndexResult`. Wiring them into the
  report is a phase 4 change to a frozen domain model, and it needs its own
  decision.

## Alternatives considered

**Recover partial symbols from a file with a syntax error.** Rejected: the
salvaged declarations are disproportionately the ones near the error, and a
half-parsed signature produces a confident finding against an interface that
does not exist.

**Pair renames by name similarity** (`timeout` → `timeout_s` scores highly).
Rejected: it is a heuristic dressed as a fact, it is not reproducible across
implementations of the metric, and it fails in exactly the case that matters —
a rename to a *better* name is usually not a similar one.

**Count skipped files without naming them.** Rejected: `AnalysisStats` already
counts, and a count tells a reader that something was missed without telling
them what to do about it.
