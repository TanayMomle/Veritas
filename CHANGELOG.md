# Changelog

Every notable change to Veritas, in the format of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) over the surfaces
listed in [the release documentation](docs/release.md#what-the-version-covers) —
which is a shorter list than "everything in the repository", deliberately.

This file is written, not generated. `python -m tools.release changelog` drafts
a section from `git log` as raw material; commit subjects describe what an
author did, and a changelog describes what a reader gets.

`0.1.0` appears in the repository's history as a development version. It was
never tagged and never published, so it has no section here.

## [Unreleased]

Bound for 1.0.1. Nothing here changes what Veritas reports: the golden
snapshots regenerate byte for byte.

### Fixed

- **The documented `git` process count contradicted itself.** The README and the
  progress notes said six per analysis; the architecture overview said three.
  Both are true of different runs — three for a single revision, six for a pull
  request — and neither said which.
- **The architecture diagram listed seven of the eight verification rules.**
  `V004-return-type-mismatch` was missing from `docs/architecture/pipeline.svg`.
- **The README understated the type-checking scope.** `mypy --strict` covers
  `src/veritas`, `tests` and `tools`, not only the core and shared layers.
- **The compatibility matrix gave the wrong reason for the Python 3.12 floor.**
  It is PEP 695 generic classes; there is no `type` statement in the tree.
- **The package docstring credited layering enforcement to review** rather than
  to `tests/test_architecture.py`, and omitted `veritas.api` from the layers.
- **`python -m tools.benchmark` announced every synthetic size before running
  any of them**, so a workload that takes minutes looked finished while it ran.
- **Invalid benchmark arguments raised tracebacks** — and `--repetitions 0` only
  after the first workload had already run. `--sizes` and the run counts are now
  validated by argparse, so a typo is a usage error before any work starts.

### Added

- Pull request and issue templates, including a false-positive report form —
  the report [CONTRIBUTING.md](CONTRIBUTING.md) says is triaged ahead of feature
  work.
- Test coverage for the benchmark command line, which previously had none.

## [1.0.0] - 2026-08-07

First public release. Veritas verifies whether documentation is still true,
using an AST rather than a language model, and reports every claim it could not
decide rather than counting it as agreement.

### Added

- **Code intelligence.** A tree-sitter symbol table for Python, and a semantic
  diff between two revisions that produces typed `SemanticChange`s rather than
  text hunks. Anything that reduced coverage — a skipped file, a parse failure,
  a name claimed twice — is reported as a `Diagnostic`.
- **Claim extraction.** Markdown and docstrings become `Claim`s, each carrying
  the rule that produced it and the evidence it saw. Documented Python snippets
  are parsed with the standard library's `ast` and never executed.
- **Verification.** Eight rules, dispatched by claim kind, each abstaining
  unless it can cite the code. Sixteen of thirty-six reason codes are
  abstentions; `UNVERIFIABLE` is a reported outcome, not a silent one.
- **Command line.** `veritas analyze <path>` with text and JSON reports,
  `--include`, `--fail-on`, `--quiet`, `--verbose`, `--output`, and exit codes
  that distinguish "documentation is broken" (`1`) from "Veritas could not
  answer" (`≥ 2`).
- **Pull requests.** A verified webhook, a git-backed source provider that reads
  an existing checkout and spends a constant number of git processes, review
  comments and a check run. Comments carry a fingerprint marker, and a comment
  without one is never modified.
- **Analysis explorer.** SQLite persistence with no ORM and no install extra, a
  REST API serving stable DTOs, and a React dashboard that reads
  `GET /capabilities` and renders the reason a surface is unavailable rather
  than an empty table.
- **AI-assisted remediation.** A proven break becomes a deterministic prompt
  built from its own citations; four providers are reached over `urllib` with no
  vendor SDK; four checks stand between an answer and a patch. The model never
  decides whether documentation is wrong, and never chooses where a patch
  applies.
- **Release engineering.** Packaging with a single authoritative version, a
  tag-driven release workflow, install verification from a built wheel, a
  benchmark harness outside the product tree, and the documentation set under
  [`docs/`](docs/).

### Known limitations

Recorded rather than hidden. The full list, with what each one costs, is in
[limitations](docs/limitations.md); the reasoning behind each is in the debt
register in [progress](docs/progress.md#technical-debt).

- Python is the only language with an adapter.
- `veritas analyze` reads one revision, so the two rules that need change
  evidence abstain on the command line.
- Remediation has no production caller: it is reachable from `build_remediation`
  and wired into no surface.
- The golden corpus under `tests/fixtures/corpus/` is specified and empty.
- The dashboard has no authentication and binds loopback.
- `ruff format` is enforced on code written from this release onward, not
  retroactively.

[1.0.0]: https://github.com/veritas-dev/veritas/releases/tag/v1.0.0
