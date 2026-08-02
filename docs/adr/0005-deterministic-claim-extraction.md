# ADR 0005 — Extraction reads only what it can defend, and explains every claim it makes

- **Status:** Accepted
- **Date:** 2026-08-02
- **Related:** [0001](0001-deterministic-verification.md), [0004](0004-conservative-symbol-extraction.md)

## Context

Phase 2 turns documentation into claims. Documentation is not source code, and
three properties of it make that harder than running a Markdown parser over the
tree.

**Prose has no grammar for assertions.** "The default timeout is 30 seconds"
asserts something checkable; "timeouts are generous" does not; and nothing in
the text marks which is which. Any rule that reads the first will read some of
the second.

**Backticks mean "monospaced", not "symbol".** A README writes `` `true` ``,
`` `--verbose` ``, `` `README.md` `` and `` `Client.fetch` `` in exactly the same
markup. The last is a symbol reference and the first three are not, and
`README.md` parses as a valid dotted name.

**Documentation names things loosely.** It writes `fetch()`, not
`mypkg.client.Client.fetch`; it writes `client.fetch(url)` where `client` is a
variable the reader is expected to infer. A claim whose subject resolves to
nothing is indistinguishable, downstream, from a documented symbol that was
deleted — which is a finding.

Under [ADR 0001](0001-deterministic-verification.md) a false positive costs more
than a missed finding. Extraction is where that cost is incurred: a verifier can
only be as precise as the claims it is handed, and a claim invented from a
misread sentence produces a confident, wrong, and *fully explained* finding.

## Decision

Five rules, and all five are enforced by tests rather than by review.

**1. Structure is parsed; prose is matched on a fixed anchor.** Anything that is
program structure — a call, a value, a type — goes to :mod:`ast`. A regular
expression that accepts `30` also accepts `30 seconds`. Regular expressions are
used only for lexical scanning: where a fence opens, where a section header sits,
which line is a table delimiter. Prose rules exist, but each one requires its
operands to have been written as code spans, and the captured value must then
parse as a value. Recognise liberally, claim conservatively.

**2. A claim is skipped rather than approximated.** Every extractor funnels
through one builder, and a draft that cannot become a well-formed `Claim` yields
nothing. An inline span claims a symbol only if it is *dotted* or *called*; a
parameter table claims nothing unless a heading named its subject in a code
span; a route claims nothing unless a handler is written beside it. Each of
those is a real loss of coverage, taken knowingly.

**3. Confidence is a band, and it never measures truth.** Three named bands —
`CERTAIN`, `STRONG`, `MODERATE` — each naming a class of evidence. There is
nothing below `MODERATE` because a reading less certain than that is not
extracted. Whether a subject resolves against the symbol table never influences
a band: that is evidence about the code, not about reading, and mixing the two
would put a verdict inside extraction.

**4. Every claim carries the reason it exists.** A `ClaimProvenance` records the
rule, the band and structured `key=value` observations, so "why was this claim
extracted?" is answerable from the record alone. Provenance lives in the
analysis layer, beside the claim rather than on it: a verification rule is a pure
function of `(claim, context)`, and giving it an extractor's reasoning to consult
is the coupling ADR 0001 exists to prevent.

**5. One assertion is one claim.** An interface-shaped call yields a signature
claim and no parameter claims; claims are deduplicated by their line-independent
identity; an existence claim is dropped when a stronger claim about the same
subject sits on the same line. Two rules recognising one sentence is how a
checker earns two comments on one line, and the second one is what teaches a
reviewer to skim the first.

Two consequences of the frozen domain model are accepted rather than worked
around. `Claim.subject` must be a resolvable dotted reference, so a route
documented without its handler cannot be expressed and is recorded as a
`CLAIM_SUBJECT_UNKNOWN` diagnostic. `Claim.identity` does not include `target`,
so several parameters documented on one physical line collapse to one claim.

## Consequences

**Good**

- The precision corpus is empty and stays empty: a fixture of constructs that
  look like claims yields none, and loosening any rule fails that test first.
- Every claim is explainable in one line, from deterministic evidence.
- Extraction runs with no network, no model and no repository — the pipeline is
  exercised end to end over a dictionary of files.
- Two parsers, each strict where it needs to be: tree-sitter reads repository
  source it did not write, `ast` reads a snippet that must be valid to be
  claimed about.

**Bad, and accepted**

- **Recall is visibly low in prose.** "The default timeout is 30 seconds" is not
  a claim unless both operands are in backticks. Most real README sentences are
  not.
- **Routes are barely covered.** Documentation rarely names the handler beside
  the endpoint, so most documented routes become a diagnostic rather than a
  claim.
- **Examples referring to unbound receivers stay unresolvable.** A doctest that
  uses a `client` fixture nobody constructs produces claims about a name no
  symbol table contains. Phase 3 must treat "absent from the table" carefully;
  this is the largest false-positive risk this phase hands downstream.
- **Two Python parsers must be kept in step** for anything they both touch. Only
  docstring recognition is shared today, and it is shared by calling the same
  function rather than by reimplementing it.
- **The Markdown subset is a maintenance surface.** Indented code blocks and
  setext headings are unread, and a construct the scanner misclassifies could in
  principle move a span.

## Alternatives considered

**Extract from any sentence containing a number and a nearby identifier.**
Rejected: it is the rule that produces "the default timeout is 30 seconds"
*and* "we retried 3 times last quarter", and nothing downstream can tell them
apart.

**Use embeddings to decide which symbol a paragraph is about.** Rejected here
and permitted later: under ADR 0001 that is a linking problem whose wrong
answers must produce `LIKELY_STALE`, never a deterministic claim.

**Attribute a docstring to the nearest enclosing indexed symbol.** Rejected: a
nested function's docstring would be attributed to the function around it, and
every claim in it would be verified against the wrong signature. Exact span
equality means it pairs with nothing and is reported.

**Widen `ClaimExtractor` to carry a symbol so docstrings fit the port.**
Rejected: one implementation needs it and every future one would carry it. The
docstring extractor takes the pair explicitly instead.
