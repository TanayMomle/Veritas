# ADR 0002 — Hexagonal core; GitHub is an adapter, and the CLI ships first

- **Status:** Accepted
- **Date:** 2026-08-01

## Context

The obvious way to build Veritas is as a GitHub App: receive a webhook, clone,
analyse, comment. It is also the shape that makes the interesting part of the
system untestable.

Under that design, running the verification engine requires a GitHub App
registration, a webhook tunnel, a repository with a real pull request, and
network access. Every iteration on a verification rule — the actual product —
would cost a round trip through infrastructure that has nothing to do with the
rule. Rules would end up tested through mocks of an HTTP client, which tests the
mock.

There is a second problem. The engine's precision is the product claim, so it
has to be *measurable*: run the analyser over a corpus of before/after
repository pairs and compare findings to a known-good answer. That is impossible
if analysis requires a forge.

## Decision

Dependencies point inward, with no exceptions:

```
veritas.shared    leaf utilities; imports nothing from veritas
veritas.core      domain models and ports; imports only veritas.shared
veritas.analysis  the engine; imports core + shared, never adapters
veritas.adapters  tree-sitter, GitHub, SQLite, LLM providers
veritas.cli       first production interface to the engine
veritas.api       HTTP surface for the dashboard
```

`veritas.core` defines abstract ports — `LanguageAdapter`, `ClaimExtractor`,
`ClaimVerifier`, `FixGenerator`, `SourceProvider`, `ReportPublisher`,
`ReportStore` — that outer layers implement. The engine depends on the
interfaces; it never learns what satisfies them.

The rule is executable: `tests/test_architecture.py` parses every module under
`src/veritas` and fails the build on a violation. A layering rule that lives only
in a README does not survive a deadline.

**The CLI is built before the GitHub App.** It is the first *production*
interface, not a debug tool:

- It is the fastest feedback loop while building the engine.
- It is the demo that works with no infrastructure at all.
- It gives users a pre-commit and CI entry point that never depends on a forge.
- It forces `AnalysisReport` to be complete on its own, before a webhook payload
  can quietly become the real interface.

## Consequences

**Good**

- The engine runs offline against a local checkout: no network, no database, no
  webhook tunnel. The golden corpus becomes possible.
- Verification rules are unit-testable against a hand-built `SymbolTable`, with
  no parser involved (`tests/unit/core/test_ports.py` demonstrates a full cycle
  using only fakes).
- Swapping SQLite for Postgres, or adding GitLab, touches one adapter.
- Reviewers can read the interesting logic without wading through integration code.

**Bad**

- More indirection than a script. Adding a capability means touching a port and
  an implementation rather than one function.
- Ports written before their implementations risk being wrong. Mitigated by
  keeping them minimal — `SourceProvider` has three methods — and by treating an
  awkward port as a signal to change it in the phase that first implements it.

## Related

- [ADR 0001 — Deterministic verification](0001-deterministic-verification.md)
- [Architecture overview](../architecture/overview.md)
- Enforcement: `tests/test_architecture.py`
