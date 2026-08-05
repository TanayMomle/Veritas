# Verification

How a claim meets the symbol table, and why so many of them come back with no
answer.

```
AnalysisContext ─► VerificationContext ─┐
                                        ├─► VerificationEngine ─► VerificationResult
              RuleRegistry ─► rules ────┘
```

Source: [`veritas/analysis/verification/`](../../src/veritas/analysis/verification/)

This layer answers *is it still true?* It never asks what the documentation
meant — that was stage four's job, and it is finished
([ADR 0006](../adr/0006-verification-evidence-and-abstention.md)).

## What a verdict rests on

Two kinds of evidence exist, and only one of them decides anything.

| Evidence | Source | Available on |
| --- | --- | --- |
| **State** | The head symbol table contradicts the claim | every run |
| **Change** | A `SemanticChange` says *how* it became false | incremental runs only |

**State decides the verdict; a change explains it.** That split is what lets the
engine run identically on a pull request and on a full scan of one revision.
`Finding.changes` is empty on a full scan, and that is the honest representation
rather than a missing feature.

One rule breaks the pattern, on purpose. `V006` reports a documented symbol as
broken *only* with change evidence, because "absent from the head table" is
indistinguishable from a member inherited from an unindexed base, a name
re-exported under a path the table does not index, or a package this repository
never owned.

## The rules

| Rule | Claim kind | Reports broken when | Abstains on |
| --- | --- | --- | --- |
| `V001-signature-mismatch` | `SIGNATURE` | a documented **keyword** names no parameter; a documented default contradicts a declared literal; the positional count exceeds capacity; matched positionals are in the wrong order | a positional name matching nothing, non-literal defaults |
| `V002-parameter-missing` | `PARAMETER_EXISTS` | the name is absent and there is no `**kwargs` | `**kwargs`, non-callable subject |
| `V003-default-mismatch` | `DEFAULT_VALUE` | the parameter is required while a default is documented; both defaults are literals and differ | absent parameter (see below), non-literal either side, variadic |
| `V004-return-type-mismatch` | `RETURN_TYPE` | head declares an annotation, both sides are simple type expressions, and they differ | no annotation, subscripts, unions, differing qualification |
| `V005-constant-mismatch` | `CONSTANT_VALUE` | both values are literals and differ | not a constant, no bound value, non-literal |
| `V006-symbol-missing` | `SYMBOL_EXISTS` | the diff records a removal or a rename | everything else |
| `V007-route-missing` | `ROUTE` | the handler declares routes and the documented one is not among them | a handler declaring no route at all |
| `V008-example-mismatch` | `USAGE_EXAMPLE` | the callee was removed or renamed | anything else — a usage claim carries no signature |
| `V000-unverifiable` | — | never | it *is* the abstention |

`CLI_FLAG` has no rule: nothing extracts one and nothing indexes one, so a rule
would be unreachable code. `PROSE` has none by construction.

## Three guards that give up real findings

**Receiver binding.** Phase 1 indexes `self` and `cls` because they are written
in the signature, and left this layer to decide how a documented call binds them.
Two views of one declaration exist and rules must not confuse them: **name
lookups use the declared signature** so documentation that does mention `self`
still matches; **arity and order use the bound signature** so a bound call is not
measured against a slot the caller never fills. The receiver is dropped only when
the declaration is a method whose first parameter is literally `self`/`cls` *and*
the documentation does not name it too — `Client.fetch(self, url)` is the unbound
spelling and is compared unbound.

**Literal-only comparison.** `timeout=DEFAULT_TIMEOUT` and a documented `30` are
different text and may be the same number. Values are compared only when both
sides parse as literals, by the `repr` of `ast.literal_eval` — so `'utf-8'`
matches `"utf-8"` and `30` matches `0x1E`, while a named value abstains. Sets are
refused outright: their `repr` depends on hash ordering, and a verdict that
changes with `PYTHONHASHSEED` is not a verdict.

**Ownership.** A repository owns a root when it declares a module under it. A
reference that resolves to nothing is classified as `UNRESOLVED_IN_SCOPE` or
`UNRESOLVED_UNOWNED`; both abstain, and the distinction is what stops
`requests.get(url)` and a doctest receiver nobody constructs from reading as
deleted symbols. It also makes a gap in our *own* namespace visible instead of
buried among other people's packages.

## Explanations are rendered, not written

A rule emits a `ReasonCode` plus the structured operands it observed; the message
is rendered from a fixed template table. No rule formats its own prose, because a
rule that can say anything cannot be checked against what it saw. Two invariants
are enforced at construction and pinned by tests: every code has a template whose
placeholders are all supplied, and every code declares the verdict it belongs to
— so a rule cannot report a contradiction under a reason meaning agreement.

36 codes: 12 contradictions, 8 agreements, 16 abstentions. The abstentions are
the interesting half. They are the complete taxonomy of what Veritas declined to
answer, and they are the whole content of an `UNVERIFIABLE` finding.

## One claim, one answer

A rule returns `None` when it abstains, per the frozen port. The **engine** turns
the first abstention into a single `UNVERIFIABLE` finding, and only when no rule
reached a verdict. So a break and a shrug never appear on the same line, and a
claim three rules declined is still one gap rather than three comments.

Two consequences worth naming:

- A `SIGNATURE` claim is several assertions in one call. The **first
  contradiction** in a fixed order is reported — keywords as written, name before
  default, then arity, then ordering — and a signature is called consistent only
  when *every* element was checked and agreed.
- `V003` **abstains** when the parameter is absent, deferring to `V002`. Every
  construct that produces a default claim produces a parameter claim on the same
  line, so nothing is lost; if a future extractor breaks that pairing, this
  becomes a false negative rather than a wrong finding.

## What is deliberately absent

**No `DOCSTRING_CHANGED` suppression.** Claims are extracted at *head*, so a
docstring the author already fixed produces a claim that verifies as consistent
by itself. Suppressing on the change kind would hide a break where the author
edited a neighbouring sentence.

**No verification diagnostics.** The `UNVERIFIABLE` finding is the coverage
record, carrying the claim, the reason and the candidates. A second channel
saying the same thing is the noisy output ADR 0004 warns about.

**No confidence.** `Claim.confidence` measures how sure the extractor was that it
*read* correctly. A rule consulting it would make a verdict depend on an
extractor's opinion. A test asserts the output is unchanged when every claim's
confidence is rewritten.

## Determinism

Same context in, same findings out, in the same order, with the same reasons and
the same fingerprints. Two snapshots under
[`tests/fixtures/verification/`](../../tests/fixtures/verification/) pin it:

```bash
.venv/Scripts/python -m tests.regenerate_golden
```

`guide.findings.json` pins a stale guide against an edited package: 29 findings,
10 broken, 14 consistent, 5 unverifiable. `hazards.findings.json` is the one that
matters — **20 findings and none of them broken**, over a fixture where every
construct looks verifiable and is not. It is the file that fails loudest when a
rule is loosened, which is the point: precision is the product.

Findings are ordered by location, then by the claim's own identity, then by rule
id. The claim identity is in the key rather than just its kind because one line
can carry several claims of one kind, and a key that cannot separate them falls
back on the order the claims arrived in — an order the engine does not control.
