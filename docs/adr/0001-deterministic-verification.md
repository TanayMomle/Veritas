# ADR 0001 — Verification is deterministic; embeddings and LLMs are assistants

- **Status:** Accepted
- **Date:** 2026-08-01
- **Supersedes:** —

## Context

Veritas must decide whether a piece of documentation is still true after a code
change. There are two credible ways to make that decision.

**Semantic similarity.** Embed the documentation and the code, compare them, and
report drift when the similarity falls. Cheap to build, covers arbitrary prose,
and is what most "AI documentation" tools do.

**Structural comparison.** Parse the code into a symbol table, extract the
structured assertions the documentation makes, and compare them field by field.
More work, narrower coverage, but each result is a fact rather than a score.

The decision is forced by where Veritas runs. Findings appear on pull requests,
inside someone else's review. That environment has an asymmetric cost function:

- A **missed finding** costs one stale sentence, which is the status quo.
- A **false positive** costs reviewer attention and, repeated, the tool itself.
  Teams do not tune noisy bots; they mute them. The second false positive is
  usually the last one anybody reads.

A similarity score cannot be defended in review. "0.71 cosine distance" is not
an argument a reviewer can check, and it is not reproducible across model
versions — the same pull request could produce different findings next quarter.

## Decision

Verdicts are produced by structural comparison only.

| Layer | Mechanism | Strongest verdict it may produce |
| --- | --- | --- |
| Verification | Symbol table ↔ claim rule engine | `VERIFIED_BROKEN` |
| Linking | Sentence embeddings | `LIKELY_STALE` |
| Remediation | LLM | *none — it does not vote* |

Three rules follow, and all three are enforced by types rather than by review:

1. `Finding` rejects construction with `VERIFIED_BROKEN` unless it carries at
   least one piece of `Evidence` citing a code location.
2. `Finding` rejects `VERIFIED_BROKEN` for any claim whose kind is `PROSE` —
   the only kind embeddings can reach.
3. `FixGenerator` receives a `Finding` that already has a verdict. It has no
   channel through which to change one.

Embeddings are used for *linking*: deciding which paragraph is about which
symbol when the prose names none explicitly. That is a retrieval problem, which
is what embeddings are good at, and a wrong answer produces an advisory note
rather than a false accusation.

The LLM writes the replacement text for a break the AST has already proven. A
reviewer checks that diff against the cited signature in seconds.

## Consequences

**Good**

- Every finding is a citation: documented value, actual value, file and line.
- Results are reproducible. Same input, same output, no model version in the
  loop, no network call in the hot path.
- Rules are pure functions of `(claim, context)`, so the golden corpus is a real
  regression net and precision is measurable rather than asserted.
- The common case costs no inference, so Veritas can run on every push.

**Bad**

- Recall is lower. Behavioural prose — "this function is thread-safe" — is
  reported as `UNVERIFIABLE`, not as a finding. We accept a visible coverage gap
  over an invisible error rate.
- Every new claim shape needs a rule. Coverage grows linearly with effort
  instead of arriving free with a model.
- Language support is per-adapter work.

**Rejected alternative — embedding-weighted verdicts.** Blending similarity into
the verdict would raise recall and destroy the property the product is built on:
that a Veritas finding is always right. Precision is the product.

## Related

- [ADR 0002 — Hexagonal architecture](0002-hexagonal-architecture.md)
- [ADR 0003 — Embeddings stay optional](0003-optional-embeddings.md)
- Enforcement: `src/veritas/core/models/findings.py`,
  `tests/unit/core/test_findings.py`
