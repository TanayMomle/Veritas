# ADR 0006 — A verdict rests on state, a change explains it, and everything else abstains

- **Status:** Accepted
- **Date:** 2026-08-05
- **Related:** [0001](0001-deterministic-verification.md), [0004](0004-conservative-symbol-extraction.md), [0005](0005-deterministic-claim-extraction.md)

## Context

Phase 3 decides truth. Everything before it was allowed to be liberal; this
layer is where [ADR 0001](0001-deterministic-verification.md)'s asymmetric cost
function is actually paid, because this is the layer that produces the finding a
reviewer reads.

Four forces shape it, and three of them are inherited limits rather than choices.

**A run may have no diff.** `AnalysisTarget.base_revision` is documented as
`None` for a full scan of a single revision, "where every claim is checked from
scratch rather than only those touched by a diff". A design in which every
verdict requires a `SemanticChange` produces zero findings on such a run.

**Absence is not deletion.** Three separate gaps make "not in the head symbol
table" unprovable as a claim about the code. A class inherits members from bases
`Symbol` does not record. A package re-exporting a name is not indexed under the
name it re-exports (debt item 4). And documentation names things this repository
never owned — a third-party call in an example, a doctest receiver nobody
constructs (debt item 8, which phase 2 flagged as *"the largest false-positive
risk this phase hands downstream"*).

**`self` is written in the signature.** Phase 1 indexes it deliberately and
recorded that *"deciding how a documented call binds them is a verification
question"* (debt item 3, *"the phase 1 gap most likely to produce a false
positive"*). Documentation writes `client.fetch(url)`; the code writes
`def fetch(self, url)`.

**Text is not value.** The symbol table stores defaults and constants as source
text precisely so `timeout=DEFAULT_TIMEOUT` and `timeout=30` stay
distinguishable. Comparing that text to a documented `30` calls one of them a
break because of how it was spelled.

## Decision

**1. State decides the verdict; a change explains it.** A contradiction is
reported when the head symbol table itself contradicts the claim. Where the diff
recorded *why* the state differs — a rename, a removal, a moved default — the
change is attached and named in the reason, so the `because:` line is the
author's actual edit rather than a rule's paraphrase. On a full scan there is
nothing to attach, `Finding.changes` is empty, and the verdict is unchanged.

The one exception is existence, and it goes the other way: `V006` reports a break
*only* with change evidence, because absence has three innocent explanations and
the head table cannot tell them apart.

**2. Abstention is a first-class result with a taxonomy.** A rule returns `None`
per the frozen port, carrying an enumerated reason; the engine renders it as one
`UNVERIFIABLE` finding, and only when no rule reached a verdict. Sixteen
abstention codes name every way the engine declines: ambiguity, unowned and
in-scope unresolved references, `**kwargs` absorption, non-comparable values and
types, a missing annotation, a positional placeholder, a non-callable subject, a
handler with no routes. `UNVERIFIABLE` is not a failure — it is the denominator
that makes "no findings" mean something.

**3. Comparison is by value, and only where both sides are values.** Two values
are compared as the `repr` of `ast.literal_eval`, which parses and never
executes. When either side names a value instead of stating one, the answer is
neither equal nor unequal but *not comparable*, and the rule abstains. Sets are
refused because their `repr` depends on hash ordering. Types are compared only as
simple expressions: `int` against `str` is a contradiction, `list[str]` against
`Sequence[str]` is a modelling choice, and `Client` against `mypkg.Client` is one
name at two levels of qualification.

**4. The receiver is bound in the verifier, and only for arity.** Name lookups
use the declared signature so documentation mentioning `self` still matches;
arity and order use the bound signature so a bound call is not measured against a
slot the caller never fills. The receiver is dropped only when the declaration is
a method whose first parameter is literally `self`/`cls` and the documentation
does not name it too. A documented call on a class is answered against the
constructor the class declares — and abstains where it declares none, because the
constructor is then inherited from a base the table does not record.

**5. Ownership is derived, and used only to explain.** A repository owns a root
when it declares a module under it. An unresolved reference is classified
in-scope or unowned; both abstain, and the distinction is what keeps a real gap
in our own namespace visible rather than buried among other people's packages.

**6. No rule writes prose, picks a severity, or builds a `Finding`.** A rule
returns an `Outcome`; the verdict is read off the reason code, the message is
rendered from a template table, the severity comes from one policy map, and a
single builder constructs every finding. The port entry point is `final`, so
there is no route around any of it.

## Consequences

**Good**

- Full-scan and incremental runs use one code path, and the golden corpora prove
  both. A break found without a diff is still a citation.
- Every explanation is a code plus operands, so "why did this fire?" is
  answerable from the record and a loosened rule fails a test rather than
  shipping.
- The precision corpus is 20 findings and no breaks over a fixture where every
  construct looks verifiable. It is the analogue of `near_misses.claims.json` one
  stage later.
- Rules are pure functions of `(claim, context)` and are dispatched by
  declaration, so a new rule is a new class and one more argument to the
  composition root.

**Bad, and accepted**

- **Recall is visibly low, and most of it is by design.** On a full scan `V006`
  and `V008` prove nothing at all. A return type on an unannotated function is
  never checked, and most real functions are unannotated. A `**kwargs` signature
  cannot be shown to lack a keyword even when the diff says it was removed.
- **A documented positional name is never an assertion.** `fetch(address, …)`
  against `def fetch(self, url, …)` abstains, because the author's placeholder is
  theirs to choose. The arity and ordering checks recover part of it, not all.
- **A signature claim reports one contradiction.** Several elements can disagree;
  the first in a fixed order is the finding, and the rest are not reported until
  it is fixed.
- **`V003` depends on `V002` receiving a claim.** The deferral relies on
  extraction pairing a parameter claim with every default claim. It does today;
  if that changes, a default on an absent parameter becomes a false negative.
- **`UNVERIFIABLE` outnumbers everything on real documentation.** That is honest
  and it is also a presentation problem this phase does not solve.

## Alternatives considered

**Require a `SemanticChange` for every verdict.** Rejected: it reads well as a
pipeline — claim, change, evidence, reason, verdict — and it silently deletes
full-scan mode, which the domain model explicitly provides for. It would also
make every verdict depend on the diff layer's rename pairing, which
[ADR 0004](0004-conservative-symbol-extraction.md) is careful to describe as
*"only ever the explanation attached to a finding, never the finding itself"*.

**Report a documented symbol as broken when the head table lacks it.** Rejected:
it is the single highest-volume false positive available, and it fires on
inheritance, on re-exports and on every third-party name in an example. Change
evidence is narrow, and it is defensible.

**Compare defaults and constants as text.** Rejected: it reports `'utf-8'`
against `"utf-8"` as a break and calls `DEFAULT_TIMEOUT` against `30` a break
too. Both are spelling, and neither is a fact about the interface.

**Strip `self` in the parser instead.** Rejected: the parser reports what is
written, and a `Signature` missing a parameter the source declares would be wrong
for every consumer that is not this rule set. Binding is a property of the call
being documented, and only the verifier can see the call.

**Suppress findings on `DOCSTRING_CHANGED`.** Rejected: claims are read at head,
so a corrected docstring already verifies. Suppression would hide a break where
the author edited a neighbouring sentence in the same docstring.

## Related

- Enforcement: `src/veritas/analysis/verification/`,
  `tests/unit/analysis/verification/`
- Precision corpus: `tests/fixtures/verification/hazards.findings.json`
- Narrative: [verification](../architecture/verification.md)
