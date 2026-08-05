# ADR 0009 — The dashboard is a second reader, and persistence is an analysis-layer port

- **Status:** Accepted
- **Date:** 2026-08-06
- **Related:** [0002](0002-hexagonal-architecture.md), [0003](0003-optional-embeddings.md), [0007](0007-cli-report-surface.md), [0008](0008-github-workflow-integration.md)

## Context

Phase 6 gives the engine a second reader: a browser. Four questions had to be
answered before any of it could be written, and three of them were deferred here
in writing by earlier phases.

**Nothing keeps an analysis.** History, a repository overview and statistics are
all the same question — *compare this run to the previous ones* — and nothing in
the repository stores a run. `ReportStore` exists in `veritas.core.ports` and has
**zero implementations** after five phases.

**And it cannot be the port persistence needs.** `ReportStore.save` takes an
`AnalysisReport`, and a report has no channel for a `Diagnostic`: `Diagnostic`
lives in `veritas.analysis`, `AnalysisReport` in `veritas.core`, and the
dependency rule forbids the import that would join them
([ADR 0007](0007-cli-report-surface.md) §1). A dashboard built on stored reports
alone would show *no findings* for a repository where forty files failed to
parse — the exact failure `Diagnostic` exists to prevent. Debt item 1 left this
open explicitly: *"revisit when a store exists and a second consumer needs
them."* Phase 5 supplied the second consumer; this phase supplies the store.

**The composition root is inside a frozen layer.** `build_pipeline` and
`build_provider` live in `veritas.cli.wiring`, and `veritas.api` may not import
`veritas.cli`. Debt item 22 set the trigger for moving them at *"a third caller"*.

**And `veritas.api` had a declared shape but no content.** The layer is named in
[ADR 0002](0002-hexagonal-architecture.md) and in the rule table of
`tests/test_architecture.py`; what it may do had never been decided.

## Decision

**1. The dashboard is an outer adapter on the same terms as the forge.**
`veritas.api` reads stored analyses, renders them as DTOs, and calls
`AnalysisPipeline.run` for the one endpoint that asks for a new one. It cannot
verify a claim, extract a document or derive evidence, and two architecture tests
enforce it — the same pair phase 5 put on `veritas.adapters.github`, for the same
reason: a second surface that could compute a finding would eventually disagree
with the first on the run where it mattered.

A third test narrows it further. Only `veritas/api/mapping.py` may construct a
finding, analysis or repository response model, so *"the dashboard computes
nothing"* is one file to read rather than a claim to audit.

**2. Persistence is `OutcomeStore`, in `veritas.analysis`.** Four methods —
`save`, `get`, `find_by_key`, `list_analyses`, `list_repositories` — taking and
returning an `AnalysisOutcome`, so diagnostics are kept beside the report they
qualify. It lives in the analysis layer because that is where `AnalysisOutcome`
lives; putting it in the core would require moving `Diagnostic` there too and
rewriting three frozen phases to serve one caller, which is the move ADR 0007
rejected and this record declines again.

**`veritas.core.ports.reporting.ReportStore` is superseded and left in place.**
It is untouched, unimplemented, and now documented as such. Removing it is an
edit to frozen phase 0 with no benefit beyond tidiness; implementing it would be
a lossy convenience that a future consumer would reach for by mistake.

**Nothing is denormalised.** A stored analysis is its outcome; every counter the
dashboard shows is derived from it on the way out. An implementation may index
whatever columns it needs to order and filter rows, but a count stored beside the
report it counts is a count that can disagree with it, and a dashboard whose
totals contradict its own detail page is worse than a slow one.

**3. The store is SQLite through the standard library.** No ORM and no
SQLAlchemy, which the `service` extra had declared before a store existed. The
persisted shape is one JSON document per run plus six columns that index it; an
object mapper has nothing to map and would make this the first thing in Veritas
to need a migration tool. It is the argument [ADR 0003](0003-optional-embeddings.md)
§1 makes for the hand-written settings loader.

One consequence is load-bearing rather than incidental: **persistence needs no
install extra at all**. A CLI user can keep history without a web framework,
which is what makes `GET /capabilities` report something other than a constant.

A file written by a different `SCHEMA_VERSION` is refused, not migrated. With one
table and one writer, recreating a store is cheaper than migrating it, and a
silent half-migration is the failure mode that loses history.

**4. The composition root moves to `veritas.adapters.composition`.**
`veritas.cli.wiring` becomes a re-export with an identical `__all__`. `adapters`
is the lowest layer that can hold it — a composition root must name every
concrete implementation, and it is the only layer both entry points may import.
Every snapshot in the repository regenerated byte for byte, which is the evidence
that this was a move and not a change.

**5. The dashboard is capability-driven, and every answer carries its reason.**
`GET /capabilities` reports six optional behaviours, each with a sentence naming
the setting or install extra that decides it — in **both** states. The browser
renders that sentence verbatim where a surface cannot work; it never writes an
explanation of its own, because a second account of the deployment living in the
client would disagree the first time a setting changed.

The reason is the load-bearing half. *"History is unavailable"* sends a reader to
the issue tracker; *"history is in memory only because `VERITAS_DATABASE_URL`
does not name a durable store"* sends them to the environment.

An unrecognised database URL degrades to an in-memory store and says so, rather
than refusing to start. A reader with no database configured should see a working
dashboard that explains what is missing.

**6. Findings are scoped to one analysis, and never to history.**
`GET /findings` requires an `analysis_id`, or a `repository` whose most recent
analysis it uses. There is deliberately no mode that searches every stored
analysis: a finding that survives four pushes exists in four analyses, so a
cross-history result set would show one stale sentence four times, and the
reader's next question — *which one is current* — would have no answer on the
page. One analysis is one state of one repository, which is the only scope in
which "these are the findings" is a true sentence.

The same reasoning splits the statistics. The trend spans stored history because
*are breaks accumulating* is a question about history; the per-rule and per-path
breakdowns describe the latest analysis only, because summing them would report
one stale sentence as four.

**7. Searching, filtering, sorting and pagination are pure functions over
findings, in `veritas.api.queries`.** Not SQL, and not in the browser. Not SQL,
because at the scale Veritas targets the cost is decoding one document and the
benefit is that the interesting behaviour is testable without a database. Not in
the browser, because a table that filtered the fifty rows it happens to hold
would quietly disagree with the count beside it.

Search is case-folded substring matching over the fields the dashboard renders.
There is no ranking, no stemming and no embedding: a reader who types `timeout`
must be able to predict which rows come back, which is
[ADR 0001](0001-deterministic-verification.md)'s argument about verdicts applied
to a search box.

**8. `POST /analyses` names a repository, never a path, and is off by default.**
The name resolves beneath `VERITAS_REPOSITORY_ROOT`; without that setting the
capability reports unavailable and the endpoint refuses. An HTTP endpoint that
took a filesystem path would be a way to read any file on the host through a
browser, and no amount of validation makes that a feature.

The run is synchronous. There is no queue and no worker, deliberately: a job
runner is a second execution model with its own failure modes, and the read
surface does not depend on this endpoint at all.

**9. There is no authentication, and the process listens on loopback.** Out of
scope for v1 and deliberately absent rather than half-built, as
[the architecture overview](../architecture/overview.md) has said since phase 0.
The default bind address is `127.0.0.1` because a dashboard with no authentication
has no business binding a public interface, and an operator who fronts it with
one has to say so.

## Consequences

**Good**

- The engine has a second reader, and an architecture test proves it re-derives
  nothing. An integration test analyses the fixture repository, stores it, reads
  every endpoint back and compares the result to `tests/fixtures/cli/report.json`
  — so a divergence between the dashboard and the command line fails a build.
- `decode(encode(outcome)) == outcome` holds over the golden outcome. The store
  carries every field, including the columns the CLI wire format drops, which is
  a stronger guarantee than either existing serialisation has.
- Persistence costs no install extra, so `GET /capabilities` describes a
  deployment rather than a constant.
- Seven recorded responses under `tests/fixtures/api/` pin the wire format, taken
  from the same analysis the CLI snapshots are.

**Bad, and accepted**

- **A third serialisation shape exists.** `adapters/storage/codec.py` joins
  `tests/golden.py` and `cli/render/json_report.py`, and the layer rule leaves no
  alternative — `veritas.api` may not import `veritas.cli`, exactly as
  `veritas.adapters` may not for the two renderers of debt item 28. Mitigated by
  the round-trip test and by a contract test asserting the API's finding shape
  carries every scalar the CLI document does. Debt item 23 is widened, not
  silently.
- **`ReportStore` ends the phase that was meant to implement it with three
  would-be implementers and none.** Recorded above rather than resolved.
- **Findings are queried in Python over one loaded analysis.** Correct at the
  stated scale and contained to the store adapter plus its port when it is not.
  Debt item 35.
- **`POST /analyses` holds a connection for the length of a run**, and
  `analysis_timeout_seconds` is still unenforced (debt item 18).
- **A working-tree scan is never deduplicated.** The machinery for it ships and
  is exercised by the store's conformance tests, and this endpoint cannot use it:
  a working tree may differ between two identical requests, so returning the
  earlier answer would be returning a result for files nobody looked at. Debt
  item 34.
- **A JavaScript toolchain now lives in a Python repository.** Isolated under
  `web/`, excluded from `ruff`, `mypy` and coverage, gated by its own CI job.
- **The TypeScript types are hand-written from the Python schemas.** They can
  drift; what catches it is the recorded responses, which describe the same
  documents.

## Alternatives considered

**Add the field to `AnalysisReport` and implement `ReportStore`.** Rejected for
the third time, for the reason ADR 0007 gives: it means moving `Diagnostic` into
the core, rewriting three frozen phases. The move may still be right one day; it
is not right for one caller.

**SQLAlchemy, as the `service` extra already declared.** Rejected: one table
holding one JSON document per row has nothing for an object mapper to map, and
the dependency would have made persistence require the web framework's extra —
which would have made `GET /capabilities` a constant.

**Push filtering and sorting into SQL.** Rejected for now, and it is the change
this design is shaped to allow: the port and the adapter are the only things that
would move. Taking it before a measurement exists would repeat the mistake debt
item 7 records.

**Duplicate the composition root into `veritas.api`.** Rejected: it is exactly
what debt item 22 exists to prevent, and a third copy would drift the first time
an extractor was added.

**Search across every stored analysis.** Rejected — see §6. The scope that reads
as more powerful is the one whose results a reader cannot interpret.

**Generate the TypeScript client from the OpenAPI document.** Rejected at this
size: a generator adds a build step and a checked-in artefact to keep in sync for
eight endpoints. Revisit when the surface grows or a second client exists.

## Related

- Enforcement: `src/veritas/api/`, `src/veritas/analysis/storage.py`,
  `src/veritas/adapters/storage/`,
  `tests/test_architecture.py::test_the_api_never_derives_a_finding`,
  `tests/test_architecture.py::test_only_the_mapping_module_projects_a_domain_model`,
  `tests/test_architecture.py::test_the_storage_port_does_not_live_in_the_core`
- Snapshots: `tests/fixtures/api/`
- Narrative: [dashboard](../architecture/dashboard.md)
