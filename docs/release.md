# Releasing Veritas

How a version is decided, what it covers, and the checklist that has to pass
before a tag exists.

## What the version covers

Semantic versioning is a promise about a **public surface**, and a project that
does not say which surface is promising nothing. Veritas' is smaller than "the
repository":

| Surface | Version applies | Breaking means |
| --- | --- | --- |
| CLI arguments and their meanings | ✅ | Removing or renaming an option, or changing what one does |
| CLI exit codes | ✅ | Changing what a code means. `1` is broken documentation; `≥ 2` is no answer |
| The JSON report (`--format json`) | ✅ | Removing a field, or changing a field's type |
| REST DTOs under `/api` | ✅ | Removing a field, or changing a field's type. Also carried by `API_VERSION` |
| `VERITAS_*` settings | ✅ | Removing one, or changing a default in a way that changes an answer |
| Stored database schema | ✅ (`DOCUMENT_VERSION`, `PRAGMA user_version`) | Anything a previous version's file cannot be read by. Files are **refused, never migrated** |
| Python API (`veritas.core`, `veritas.analysis`, ports) | ✅ | Removing a public name, or changing a signature |
| Prompt wording and payload shape | Carried separately by `PROMPT_VERSION` and `PROMPT_SCHEMA_VERSION` | Both are recorded on every suggestion, so a patch read later can be traced |
| **Which findings Veritas produces** | ❌ | A new rule, a closed abstention or a fixed false positive is a *minor* change, not a breaking one |

That last row is the one worth arguing about, so it is stated rather than
assumed. Verification improves by finding more, and by declining better. If
every changed verdict were a breaking change, precision work would be
unshippable. A finding that *disappears* because a rule became more conservative
is likewise a minor change — and both are changelog entries.

Golden snapshots make either kind visible in a diff before it is released, which
is the mitigation.

## Version numbers

- **Major** — a break in any ✅ row above.
- **Minor** — new capability, new rule, new setting, a changed verdict.
- **Patch** — a fix that changes nothing in the table.

The authoritative version is `__version__` in
[`src/veritas/__init__.py`](../src/veritas/__init__.py), as text. Everything else
derives from or is checked against it:

| Where | How it stays in step |
| --- | --- |
| `pyproject.toml` | `dynamic = ["version"]`; hatchling reads the file |
| `web/package.json` | Restated, and asserted equal by `tests/test_release_metadata.py` |
| `CHANGELOG.md` | Its newest dated section must be this version |
| The git tag | `vX.Y.Z`, checked by `python -m tools.release check --tag` |
| CLI output and the text report | Read from `__version__` at runtime |

```bash
.venv/Scripts/python -m tools.release check --tag v1.0.0
```

## The changelog

[`CHANGELOG.md`](../CHANGELOG.md) is **written, not generated**. Commit subjects
describe what an author did; a changelog describes what a reader gets, and
generating one from the other produces a document nobody reads twice.

What is automated is the raw material and the check:

```bash
.venv/Scripts/python -m tools.release changelog --since v0.9.0
```

That prints an `## [Unreleased]` section listing the commits, which an editor
then rewrites into Added / Changed / Fixed / Removed. `tools.release check`
refuses a release whose newest dated section is not the version being cut.

## Checklist

Every step, in order. A release that skipped one is a release that has to say
which.

**Before the tag**

1. Debt register reviewed — anything decided during the cycle is written down in
   [`docs/progress.md`](progress.md), with what it costs while it is missing.
2. `CHANGELOG.md` has a dated section for this version, and it describes what a
   reader gets rather than what was committed.
3. Version bumped in `src/veritas/__init__.py` **and** `web/package.json`.
4. `python -m tools.release check` passes.
5. Gates green on 3.12 and 3.13:
   `pytest` · `ruff check .` · `ruff format --check tools tests/unit/tools` ·
   `mypy` · coverage ≥ 90%.
6. Dashboard gates green from `web/`: `npm run typecheck` · `npm run lint` ·
   `npm test` · `npx vite build`.
7. Snapshots regenerated (`python -m tests.regenerate_golden`) and the diff
   **read**. A regenerated snapshot is a behaviour change; a diff nobody read is
   a change nobody reviewed.
8. Benchmarks run on a named machine, and `docs/benchmarks/` updated if the
   numbers moved materially. Timings never gate a build.
9. Install verified from a built wheel in a clean environment — the `package`
   job does this on every pull request, so this step is confirming it ran.
10. Documentation reviewed: README status table,
    [limitations](limitations.md), [compatibility](compatibility.md),
    [deployment](deployment.md), [security](security.md).

**The tag**

11. `git tag -a v1.0.0 -m "Veritas 1.0.0"` on the commit that passed, then push
    the tag. The release workflow re-runs every gate from the tag rather than
    trusting the branch build.

**After**

12. Release notes on GitHub are the changelog section, not a second account
    of it.
13. `docs/progress.md` records the landing commit.

## What the automation does

[`.github/workflows/release.yml`](../.github/workflows/release.yml), triggered by
a `v*` tag:

1. Runs the full gate matrix on 3.12 and 3.13.
2. Runs `tools.release check --tag`, so a tag that disagrees with the code
   fails before anything is built.
3. Builds the sdist and the wheel with `python -m build`.
4. Installs the **wheel** into a clean virtual environment, runs
   `veritas --version`, and analyses [`examples/demo/after`](../examples/demo/after)
   end to end — a build that cannot analyse a repository is not a release.
5. Attaches both artefacts to a GitHub release whose body is the changelog
   section.

Publishing to PyPI is a separate job, guarded by a deployment environment, and
**it has never run** — this project has no registry credentials. Treat it as
unexercised code until the first release that uses it.

## Hotfixes

A patch release for a defect in a released version: branch from the tag, land
the smallest fix, add a `### Fixed` entry, bump the patch component, and follow
the same checklist. Do not fold unrelated work into it — the argument for a
hotfix is that it is small enough to read.

## What is deliberately not automated

- **Version bumps.** A tool that decides a major version from commit prefixes
  decides the promise in the table above from a typo.
- **Changelog prose**, for the reason above.
- **Publishing on merge.** A release is a decision, and the tag is where it is
  recorded.
