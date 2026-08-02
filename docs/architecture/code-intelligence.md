# Code intelligence

How a repository becomes an oracle, and how two revisions become a list of facts
a rule can match on.

```
SourceProvider ─┐
                ├─► SymbolIndexer ─► SymbolTable ─┐
LanguageAdapter ┘         │                       ├─► SemanticDiffer ─► ChangeSet
                          └─► Diagnostic[]        │
                                    SymbolTable ──┘
```

Source: [`veritas/analysis/code/`](../../src/veritas/analysis/code/) ·
[`veritas/adapters/parsing/`](../../src/veritas/adapters/parsing/)

The engine never imports the adapter. A composition root builds `PythonAdapter`,
puts it in a `LanguageRegistry`, and hands that to the indexer — which is why
the whole pipeline runs in a unit test against a dictionary of files.

## What the Python adapter extracts

| Declaration | Kind | Carries |
| --- | --- | --- |
| the file | `MODULE` | docstring, full line span |
| `class C` | `CLASS` | docstring, decorators |
| `def f` at module level | `FUNCTION` | signature, docstring, decorators, body hash |
| `def f` in a class | `METHOD` | as above |
| `NAME = value`, `NAME: T = value`, `NAME: T` | `CONSTANT` | value as source text |
| `@app.get("/path")` | `ROUTE` | `METHOD /path`, handler's signature |

Everything is source text. `timeout=DEFAULT_TIMEOUT` and `timeout=30` are
different claims even when they are the same number, and evaluating either would
mean importing the repository under analysis.

**Qualified names** come from the path: `src/mypkg/client.py` is `mypkg.client`,
because that is what an import statement and a README both write. A leading
`src` is stripped, `__init__.py` collapses to its package, and a segment that is
not an identifier is carried through unrepaired — the symbol simply fails to
resolve, which is quieter than inventing a name that matches nothing.

**Route names** embed the method and path: `mypkg.api.create_user[POST /v1/users]`.
Two methods on one handler are two documentable facts and so two symbols, and a
documentation reference to the handler still resolves, because
`normalize_symbol_reference` stops at the bracket.

**Publicity** follows Python's convention and is inherited: a method of a private
class is private. Dunders are public — `Client.__init__` is documented
constantly.

**Body hashes** cover callables only, over the block's leaf tokens with comments
and the docstring removed. Reflowing a function is not a behaviour change.
Hashing class bodies would report every method edit twice, once against the
method and once against its class.

### Deliberate limits

- **Function bodies are not walked.** A nested `def` or `class` yields no symbol.
- **Conditional blocks are.** The definition inside an `except ImportError` is
  part of the module's surface; missing it would report a documented symbol as
  absent.
- **`.pyi` stubs are not claimed.** `client.pyi` and `client.py` describe one
  module, and indexing both would put two declarations of every symbol into a
  table that must have one.
- **Locations carry lines, not columns.** Tree-sitter reports a column as a byte
  offset within the line, which is not what a reader or an editor means.
- **CLI flags are not extracted yet.** `SymbolKind.CLI_FLAG` exists; finding
  `add_argument` calls means reading function bodies, which is a different
  analysis.

## What the differ classifies

Symbols present in both revisions are compared field by field; the vocabulary is
`ChangeKind` and nothing outside it is invented.

| Observation | Kind |
| --- | --- |
| a name appeared / disappeared | `SYMBOL_ADDED` / `SYMBOL_REMOVED` |
| one departure, one arrival, same scope, same kind, identical body | `SYMBOL_RENAMED` |
| a function became a constant | `SYMBOL_KIND_CHANGED` (comparison stops there) |
| a parameter appeared / disappeared | `PARAMETER_ADDED` / `PARAMETER_REMOVED` |
| exactly one of each, same position, same kind | `PARAMETER_RENAMED` |
| the relative order of *positional* parameters changed | `PARAMETER_REORDERED` |
| default, annotation, kind, return type | `DEFAULT_CHANGED`, `ANNOTATION_CHANGED`, `PARAMETER_KIND_CHANGED`, `RETURN_TYPE_CHANGED` |
| a constant's value | `CONSTANT_VALUE_CHANGED` |
| the docstring, the body | `DOCSTRING_CHANGED`, `BODY_CHANGED` |

Two rules are worth stating on their own, and both are in
[ADR 0004](../adr/0004-conservative-symbol-extraction.md):

**Reordering keyword-only parameters is not a change.** A caller passes them by
name. Reporting it would train reviewers to skip the reorderings that do break
callers.

**Renames are 1:1 or they are not renames.** Two parameters renamed at once give
two holes and two fillings with nothing to say which maps to which, so both are
reported as a removal and an addition. A renamed *class* is never detected,
because classes carry no body hash to pair on.

Changes to a renamed symbol carry `previous_qualified_name`, so
`ChangeSet.for_symbol()` finds them under the name the documentation still uses —
which is the lookup that has to succeed for the finding to exist at all.

### Known gaps

`async` ↔ sync transitions and class renames have no `ChangeKind`. They are
absent rather than approximated: a gap in the vocabulary shows up as a missing
finding, never as a wrong one.

## Diagnostics

Anything that reduces coverage is recorded rather than skipped:
`PARSE_FAILED`, `FILE_TOO_LARGE`, `FILE_MISSING`, `FILE_UNREADABLE`,
`DUPLICATE_SYMBOL`. They travel on `IndexResult` beside the counters in
`AnalysisStats`, which say how much was skipped but never what.

`DUPLICATE_SYMBOL` is the interesting one. Two declarations can claim one
qualified name — a `@property` and its setter, two branches of an `if`, two
files that reduce to the same module name. The first in path-then-source order
is indexed and the loser is named, with both locations, because every claim
about that name is otherwise being verified against one of them arbitrarily.

`AnalysisReport` has no channel for diagnostics yet; carrying them into the
report is a phase 4 change.

## Determinism

Same revision in, same table out — and it is tested rather than asserted. Two
snapshots under [`tests/fixtures/symbols/`](../../tests/fixtures/symbols/) pin
the whole of extraction and the whole of comparison against a fixture pair:

```bash
.venv/Scripts/python -m tests.regenerate_golden
```

Regenerating is a deliberate, separate act. A snapshot that changes without an
intended change to this layer is the regression the snapshots exist to catch.
