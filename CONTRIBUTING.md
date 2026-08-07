# Contributing

Veritas has one property that everything else serves: **a finding it reports can
be defended**. A change that raises recall at the cost of precision is a change
that makes the tool easier to mute, so the review question is rarely "does this
work" and usually "what does this assert, and what does it do when it cannot".

Read [ADR 0001](docs/adr/0001-deterministic-verification.md) before proposing
anything that decides a verdict.

## Setting up

Requires Python 3.12 or newer, and Node 22 for the dashboard.

```bash
python -m venv .venv && .venv/Scripts/activate && pip install -e ".[dev,parsing,service]"
```

```bash
.venv/Scripts/python -m pre_commit install
```

## The gates

All four must pass. They are what CI runs, and they run in seconds.

```bash
.venv/Scripts/python -m pytest
```

```bash
.venv/Scripts/python -m ruff check .
```

```bash
.venv/Scripts/python -m ruff format --check tools tests/unit/tools
```

```bash
.venv/Scripts/python -m mypy
```

Coverage floor is 90%; the suite currently sits well above it, and a change that
drops it is a change with an untested branch in it.

The dashboard has its own, from `web/`:

```bash
npm install && npm run typecheck && npm run lint && npm test
```

### Why the format gate is scoped

`ruff format --check` runs over `tools/` and `tests/unit/tools/` only. Phases 0
to 7 were written before the formatter was adopted and 51 files disagree with
it; reformatting them is a separate, explicitly approved, formatting-only commit
rather than something folded into a feature. Everything written from version
1.0 onward is formatted. See
[debt 24](docs/progress.md#24-formatting-is-adopted-forward-from-phase-8--repository-wide-adoption-deferred).

`ruff check` — the lint gate — runs over the whole repository, with no
exceptions.

## The shape of the codebase

Layers, and what each may import, are in
[the architecture overview](docs/architecture/overview.md#layers). The rule is
enforced by [`tests/test_architecture.py`](tests/test_architecture.py), which
parses every module: a violation fails the build rather than a review. Adding a
top-level package means adding a line to that test, which is deliberate.

Three things that surprise people:

- **The engine may not import an adapter.** `veritas.analysis` knows nothing
  about tree-sitter, GitHub, SQLite or any model provider.
- **The CLI has no third-party dependency**, and a test asserts it. A CLI
  framework would be the first runtime dependency Veritas has.
- **Nothing outside `veritas.analysis.verification` may construct a `Finding`.**
  A second place that decides a verdict is a second place that can disagree.

## Golden snapshots

Extraction, comparison, verification, both CLI formats, both GitHub renderings,
the seven dashboard responses and the two prompts are pinned by files in
`tests/fixtures/`. Regenerate them with:

```bash
.venv/Scripts/python -m tests.regenerate_golden
```

Then **read the diff before committing it**. A regenerated snapshot is a change
to observable behaviour; a diff nobody read is a change nobody reviewed.

## Adding a verification rule

1. A rule is a pure function of `(claim, context)`. It may not read the
   filesystem, the network, or another finding.
2. It abstains unless it can cite code — a file and a line. Ambiguity is an
   abstention, never a guess.
3. It returns a reason code from `veritas.analysis.verification.reasons`; the
   verdict, the message and the severity are derived from that code. A rule does
   not write prose or pick a severity.
4. It ships with at least one positive case and one negative case that it must
   not fire on. The negative case is the one that matters
   ([the corpus README](tests/fixtures/corpus/README.md)).

## Decision records

A change that would be expensive to reverse gets an ADR: the forces, the option
you did not take, and the consequences you accepted. Copy the shape of an
existing record in [`docs/adr/`](docs/adr/).

A record that lists only benefits is not a decision record. State the cost.

## The debt register

[`docs/progress.md`](docs/progress.md) records what is deliberately missing and
what it costs while it is missing. Two conventions:

- **Adding an entry is cheaper than carrying an undocumented gap.** If you
  decide not to do something, write down why and what it costs.
- **Removing an entry requires the work**, not a rewrite of the entry.

Completed phases are frozen. They change for a critical engineering flaw, and
the change is argued before it is made — which is why an unrelated cleanup
inside a frozen file will be asked for as its own commit.

## Performance

**Measure first.** The register has said so since phase 2, and it is not a
formality: the obvious optimisation for a pull request's double index is
*wrong*, because bounding the index by the changed files changes answers.

```bash
.venv/Scripts/python -m tools.benchmark --output .benchmarks
```

A performance change is reviewed with a before and an after from the same
machine, and the methodology is in [performance](docs/performance.md).

## Pull requests

- One concern per pull request. A formatting change and a behaviour change in
  one diff cannot be reviewed.
- Say what the change asserts, and what it does when it cannot assert it.
- Update the documentation in the same commit. A README that describes the
  previous behaviour is the failure mode this project exists to detect.
- Add a `CHANGELOG.md` entry under `## [Unreleased]` for anything a user would
  notice.

## Reporting a false positive

The most valuable issue this project can receive. Include the documentation, the
code it refers to, the finding, and — if you can — a minimal repository that
reproduces it. A false positive costs more trust than a missed finding ever
recovers, so these are triaged ahead of feature work.

Security issues go to [SECURITY.md](SECURITY.md), never to a public issue.
