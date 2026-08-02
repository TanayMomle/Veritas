# Claim extraction

How documentation becomes structured, evidence-ready claims — and why so much of
it is deliberately left unread.

```
SourceProvider ─┐
                ├─► DocumentCollector ─► DocumentBinding[] ─┐
DocumentSource ─┘          │                                ├─► ClaimPipeline ─► ExtractionResult
                           └─► Diagnostic[]      extractors ┘
```

Source: [`veritas/analysis/docs/`](../../src/veritas/analysis/docs/) ·
[`veritas/adapters/parsing/python/docstrings.py`](../../src/veritas/adapters/parsing/python/docstrings.py)

This layer answers *what does this text assert?* It never answers *is it true?*
Verification has the symbol table; extraction has only the text and a rulebook
([ADR 0005](../adr/0005-deterministic-claim-extraction.md)).

## Documents

A Markdown file is one document. A Python file is many — each docstring is
documentation in its own right, lifted out with the exact lines it occupies so a
finding cites something a reader can open.

Embedded documents are paired to their symbol by **exact span equality**: the
adapter reports the span of the declaration a docstring hangs off, the symbol
table reports where each symbol was declared, and the two match or they do not.
Nothing is attributed by proximity. A docstring inside a nested function reports
a span no indexed symbol has, so it pairs with nothing and is reported as
`CLAIM_SUBJECT_UNKNOWN` — never blamed on the function around it.

The Markdown scanner is a deliberate CommonMark subset: fences, ATX headings,
GFM tables, list items, block quotes and inline code spans. Indented code blocks
and setext headings are not recognised. Everything omitted degrades into a
missing claim, never a wrong one, and fenced content is never scanned for prose.

## What is extracted

| Rule | Fires on | Claim |
| --- | --- | --- |
| `markdown.fenced-import` | `from mypkg.client import Client` in a Python fence | `SYMBOL_EXISTS` |
| `markdown.interface-call` | `fetch(url, timeout=30)` — every positional is a bare name | `SIGNATURE` |
| `markdown.usage-call` | `fetch("https://…", timeout=30)` | `USAGE_EXAMPLE` |
| `markdown.usage-keyword` | each keyword of a usage-shaped call | `PARAMETER_EXISTS` |
| `markdown.inline-symbol` | a code span that is dotted or called | `SYMBOL_EXISTS` |
| `markdown.parameter-table` | a GFM table under a heading naming one symbol | `PARAMETER_EXISTS` |
| `markdown.parameter-table-default` | its `Default` column | `DEFAULT_VALUE` |
| `markdown.prose-default` | ``the default `X` is `Y` `` | `CONSTANT_VALUE` |
| `markdown.route-literal` | `` `POST /v1/users` `` beside a named handler | `ROUTE` |
| `docstring.{google,numpy,sphinx}-parameter` | a documented parameter | `PARAMETER_EXISTS` |
| `docstring.{google,numpy,sphinx}-default` | `(default: 30)`, `Defaults to 3.` | `DEFAULT_VALUE` |
| `docstring.return-type` | `Returns:` / `:rtype:` naming a type expression | `RETURN_TYPE` |
| `docstring.signature-line` | an opening line calling the symbol itself | `SIGNATURE` |
| `docstring.interface-call` / `usage-call` / `usage-keyword` | an `Examples:` block or doctest | as above |

Three decisions inside that table are worth stating on their own.

**Interface shape versus usage shape.** `fetch(url, timeout=30)` uses parameter
names as placeholders: the author is documenting an interface, and it maps onto
a `Signature` exactly. `fetch("https://…", timeout=30)` puts a real value in a
positional slot; there is no honest name for that argument, and inventing one
would put a fabricated parameter into a claim a verifier then reports on. The
split is forced by the domain model, not chosen for convenience.

**An inline span must be dotted or called.** Backticks mean "monospaced", not
"symbol". `` `true` ``, `` `--verbose` `` and `` `timeout` `` claim nothing.
`` `README.md` `` parses as a perfectly good dotted name and is rejected by
suffix. This single restriction is what keeps the precision corpus empty.

**A receiver is resolved to the class that bound it.** `client = Client(...)`
followed by `client.fetch(url)` is how every README reads; without the rewrite
the claim is about `client.fetch`, a name no symbol table contains, and an
existence rule would fire on every example. Three conditions keep it a deduction
rather than a guess: assigned exactly once, from a call, to a name spelled the
way Python spells a class.

## Confidence

Three bands, not a score. A score cannot be defended in review and invites
tuning; a band names the *class of evidence* a rule had.

| Band | Evidence |
| --- | --- |
| `CERTAIN` 1.0 | a parse of a code construct — an `ast` call, a section header, a table cell, a route literal |
| `STRONG` 0.9 | a code construct plus one lexical judgement, or a subject inherited from a heading |
| `MODERATE` 0.75 | a fixed prose pattern whose operands were both written as code |

There is nothing below `MODERATE`: a reading less certain than that is not
extracted at all. **Resolution never influences a band** — whether a subject
exists is evidence about the code, and folding it in would smuggle a verdict
into extraction.

## Provenance

Every claim carries a `ClaimProvenance`: the rule that fired, the band it
declares, and structured `key=value` observations. It lives beside the claim in
the analysis layer rather than on `Claim`, for the same reason `Diagnostic`
does — it describes the act of extracting, and a verification rule must be a
pure function of `(claim, context)` with no access to how confidently something
was read.

```
Extracted by markdown.interface-call from construct=fenced_code[python], shape=interface.
```

One claim, one provenance record; the pipeline enforces the bijection.

## One claim per assertion

Two rules recognising one sentence is how a checker ends up posting two comments
about it. Three mechanisms prevent it:

- an interface-shaped call yields a signature claim and **no** parameter claims;
- claims are deduplicated by `Claim.identity`, which excludes line numbers;
- an existence claim is dropped when a stronger claim about the same subject
  sits on the same line.

Keyword claims quote their own `name=value` fragment rather than the enclosing
call — otherwise two keywords in one call share an identity and one is
deduplicated away.

## Diagnostics

`EXAMPLE_UNPARSEABLE` — a documented Python example that `ast` rejected.
`CLAIM_SUBJECT_UNKNOWN` — a construct that asserted something about a symbol it
never named: a route with no handler, a parameter table under no heading, a
docstring on a declaration the table does not index.

Both exist because a construct that was recognised and then declined has reduced
coverage, and under [ADR 0004](../adr/0004-conservative-symbol-extraction.md)
that is said out loud rather than dropped.

## Determinism

Same documents in, same claims out, in the same order, with the same reasons.
Two snapshots under [`tests/fixtures/docs/`](../../tests/fixtures/docs/) pin it:

```bash
.venv/Scripts/python -m tests.regenerate_golden
```

`kitchen_sink.claims.json` pins what every rule extracts and why.
`near_misses.claims.json` is **empty, and must stay empty** — every construct in
that fixture looks like a claim and is not one. It is the file that fails
loudest when a rule is loosened, which is the point: precision is the product.
