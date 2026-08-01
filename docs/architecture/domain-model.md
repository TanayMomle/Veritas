# Domain model

The vocabulary every layer shares. All types are immutable, validate on
construction, perform no I/O, and depend on nothing outside `veritas.shared`.

Source: [`src/veritas/core/models/`](../../src/veritas/core/models/)

```mermaid
classDiagram
    class SourceLocation { path; start_line; end_line }
    class Symbol { qualified_name; kind; signature; value }
    class SymbolTable { symbols; resolve() }
    class SemanticChange { kind; qualified_name; before; after }
    class Claim { kind; subject; asserted_value; identity }
    class Finding { verdict; severity; rule_id; fingerprint }
    class Evidence { summary; expected; actual }
    class AnalysisReport { target; findings; stats }

    Symbol --> SourceLocation
    SymbolTable o-- Symbol
    Claim --> SourceLocation
    Finding --> Claim
    Finding o-- Evidence
    Finding o-- SemanticChange
    Evidence --> SourceLocation
    AnalysisReport o-- Finding
```

## The oracle

### `SourceLocation`

A 1-indexed inclusive line span in a repository-relative file. Every claim,
every piece of evidence and every finding carries one — it is what turns a
verdict into a citation.

Paths are canonicalised on construction: POSIX separators, no `.`/`..`, never
absolute. That is a security boundary (paths arrive from untrusted diffs) and a
correctness one (`src\client.py` and `src/client.py` must not produce two
findings). `shifted()` maps a location inside an extracted fragment back onto
the file containing it.

### `Symbol`, `Signature`, `Parameter`

What a parser can observe with certainty.

**Annotations, defaults and constant values are stored as source text, never
evaluated.** Two reasons, both load-bearing:

- Veritas compares what is *written* in code to what is *written* in prose.
  `timeout=DEFAULT_TIMEOUT` and `timeout=30` are different claims even when they
  are the same number.
- Evaluating a default would mean importing untrusted repository code.

A consequence worth naming: `Parameter.default is None` means *required*, and a
literal `None` default is stored as the string `"None"`. The two never collide.

`ParameterKind` distinguishes positional-only from keyword parameters, which is
how Veritas tells a cosmetic rename from a breaking one: renaming a
positional-only parameter cannot break a caller; renaming a documented keyword
always can.

### `SymbolTable`

The immutable index of one revision — the truth oracle.

`resolve()` is the linking primitive. Documentation writes `` `fetch()` ``, not
`mypkg.client.Client.fetch`, so the table indexes every dotted suffix. It
returns **every** candidate:

| Result | Meaning |
| --- | --- |
| `()` | The reference names nothing that exists — a finding in itself |
| one | Resolved |
| many | Ambiguous — the verifier must abstain |

Returning candidates rather than a best guess is deliberate. A confident finding
derived from the wrong `fetch` is worse than no finding at all.

## The comparison

### `SemanticChange` / `ChangeSet`

Typed differences between two symbol tables — `PARAMETER_RENAMED`,
`DEFAULT_CHANGED`, `SYMBOL_REMOVED` — not a text diff. `ChangeKind` is the
complete vocabulary rules can match on; an unrepresented change shows up as a
missing finding, never a wrong one.

`is_breaking` is derived from the kind alone, so severity never depends on how a
rule happened to be written.

Two kinds exist for reasons that are not obvious:

- `BODY_CHANGED` — the implementation moved while the interface did not. Cannot
  break a signature claim; it is the trigger for re-examining behavioural prose.
- `DOCSTRING_CHANGED` — the author already edited the attached documentation.
  Used to suppress findings the pull request has evidently addressed.

`ChangeSet.for_symbol()` indexes renames under **both** names, because the
documentation still uses the old one — which is exactly the lookup that has to
succeed for the finding to exist.

## The assertion

### `Document`

Any text that makes claims: a Markdown file, a docstring, a fenced block.
`line_offset` is what makes embedded documentation work — a docstring is its own
document for extraction, but its findings must point at real lines in the file
that contains it.

### `Claim`

One assertion about one subject, with the text that asserted it.

`ClaimKind` is ordered by how it is verified. Everything above `PROSE` is
answerable from the symbol table with certainty; `PROSE` is not, and is the only
kind permitted to reach a heuristic verdict. Each kind declares which fields it
requires, checked at construction — a `DEFAULT_VALUE` claim without a target
parameter cannot exist.

`confidence` measures how sure the extractor is that it *read* the documentation
correctly. It never expresses how likely the documentation is to be wrong.

`identity` excludes line numbers. Two occurrences of the same assertion about
the same subject in the same file are the same claim after unrelated edits shift
them down the page.

## The answer

### `Verdict` and `Severity` — orthogonal

| Verdict | Established by | Blocks? |
| --- | --- | --- |
| `VERIFIED_BROKEN` | Symbol table contradiction | Yes |
| `LIKELY_STALE` | Heuristic — the code it describes changed | Never |
| `VERIFIED_CONSISTENT` | Checked and still true | No |
| `UNVERIFIABLE` | No rule could answer it | No |

Whether a statement is false is a question about the code. How much it matters
is a question about policy. Fusing them is how linters become noisy, so
`Severity` is a separate axis.

`UNVERIFIABLE` exists so coverage gaps are visible rather than silently
indistinguishable from correctness.

### `Finding`

Enforced at construction:

1. `VERIFIED_BROKEN` requires at least one `Evidence`. A confident verdict with
   no citation is the failure mode that gets bots muted.
2. `VERIFIED_BROKEN` is rejected for `PROSE` claims — [ADR 0001](../adr/0001-deterministic-verification.md)
   as a type constraint rather than a guideline.
3. `VERIFIED_CONSISTENT` may not carry a suggested fix.
4. `rule_id` matches `V<number>-<slug>`, so rules are greppable and suppressible
   by a stable name.

`fingerprint` is **derived, never supplied**, from the rule id and the claim's
line-independent identity. That is what lets a pull-request comment be updated
on the third push instead of duplicated.

### `AnalysisReport`

The single result type. `AnalysisStats` travels with it because "zero findings"
means nothing on its own — it could mean the documentation is honest, or that
nothing parsed. `parse_failures` must be visible, never swallowed.

`build()` deduplicates by fingerprint and orders findings for presentation:
most severe and most certain first.

## Ports

| Port | Responsibility |
| --- | --- |
| `LanguageAdapter` | Source → symbols, one language |
| `ClaimExtractor` | Documentation → claims |
| `ClaimVerifier` | `(claim, context)` → finding or abstention |
| `FixGenerator` | Verified finding → suggested rewrite |
| `SourceProvider` | Read-only repository access at a revision |
| `ReportPublisher` | Deliver a report |
| `ReportStore` | Persist reports |

`AnalysisContext` is everything a rule may consult — head symbols, claims,
changes, and optionally base symbols. Passing it explicitly, rather than letting
rules reach for a repository or global state, is what makes a rule a pure
function and the golden corpus a real regression net.

[`tests/unit/core/test_ports.py`](../../tests/unit/core/test_ports.py) runs a
full analysis cycle against fakes: no parser, no network, no database.
