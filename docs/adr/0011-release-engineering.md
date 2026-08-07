# ADR 0011 — Release tooling lives outside the product, and formatting is adopted forward

**Status:** Accepted · phase 8

## Context

Phase 8 had to make Veritas releasable without changing what it computes. Four
questions had no precedent in the repository, and each had a cheap answer that
was wrong.

**Where does release and benchmark tooling live?** The obvious home is
`src/veritas/benchmark/`, which is also the worst one: it ships in the wheel,
it becomes a new layer that `tests/test_architecture.py` has to grow a case for,
and a benchmark that imports the composition root from inside the product
inverts the dependency the whole architecture exists to keep pointing one way.

**How many places may state the version?** It was stated in three —
`pyproject.toml`, `veritas.__version__`, `web/package.json` — with nothing
keeping them equal, and the text report embeds one of them.

**Is the changelog generated?** `git log` is right there, and every release tool
in the ecosystem offers to render it.

**What happens to `ruff format`?** CI ran `ruff format --check .` and it had
never passed: the tree was written before the formatter was adopted, and 51
files across phases 1 to 7 disagree with it at the configured line length. This
was recorded as debt 24, a *version disagreement*. It is not one. No version of
ruff agrees with the tree, and the pinned older ruff additionally fails the
**lint** gate, because `PLC0415` does not exist in it and the tree carries
`# noqa: PLC0415` directives.

## Decision

**1. `tools/` is a top-level package, outside `src/`.** It holds
`tools.release` and `tools.benchmark`. It is in the sdist so a release can be
reproduced from it, and **not** in the wheel. It imports the product; the
product never imports it, and no layer rule changes. It is type-checked under
`mypy --strict` and linted like everything else.

**2. `veritas.__version__` is the single source of truth, as text.** Hatchling
reads it (`dynamic = ["version"]`), `web/package.json` restates it, and
`CHANGELOG.md`'s newest dated section must equal it.
`tests/test_release_metadata.py` fails the build on any disagreement, and
`tools.release check --tag` adds the git tag to the comparison at release time.
The version is read with a regular expression rather than imported, so the check
works in a checkout where nothing is installed — which is the state a release
workflow is in before it builds.

**3. The changelog is written; only its raw material is generated.**
`tools.release changelog` prints commits since a tag under an `## [Unreleased]`
heading for an editor to rewrite.

**4. Formatting is adopted forward.** `ruff check` stays repository-wide.
`ruff format --check` runs over `FORMATTED_PATHS` — `tools/` and
`tests/unit/tools/` — and CI and pre-commit both read that list rather than
restating it, with a test asserting they do. Ruff is pinned `>=0.16,<0.17`: the
version the tree lints clean under, not the older one the formatter hook named.
Reformatting the 51 frozen files is a separate, explicitly approved,
formatting-only commit.

**5. A benchmark never gates a build.** The harness has unit tests for its
behaviour; no test asserts a duration. Results are recorded in
`docs/benchmarks/` with the machine attached, and the workflow that runs them is
`workflow_dispatch` only.

## Consequences

**Good**

- The wheel contains exactly what phases 0–7 built. Release tooling cannot
  become an accidental runtime dependency, and `tests/test_architecture.py` did
  not gain a case.
- A version mismatch is a red build rather than a support question. The failure
  mode this repository was actually exposed to — bumping `pyproject.toml` and
  forgetting the text report — is now impossible.
- The lint gate covers the whole repository from day one of 1.0, and every line
  written from here on is formatted. Nothing frozen was touched to get there.
- The first performance numbers exist, and the control workload changed a
  conclusion: a comparison costs 1.45× a single scan, not the 2× debt 29 assumed
  ([performance](../performance.md)).

**Bad, and accepted**

- **51 files remain unformatted, and the gate does not cover them.** Formatting
  is enforced by path rather than by repository, which is a rule a contributor
  has to be told about. `CONTRIBUTING.md` and debt 24 tell them.
- **`FORMATTED_PATHS` is a list that must be maintained.** A new top-level
  directory is not formatted until somebody adds it. The test that pins CI and
  pre-commit to the list makes the omission visible in one place rather than
  three, which is mitigation, not a fix.
- **The version is duplicated into `web/package.json`.** npm needs a literal.
  The duplication is asserted rather than eliminated.
- **Publishing to PyPI is written and unexercised.** The job exists, is guarded
  by an environment, and has never run. It is honest to call it untested until
  it does.
- **Benchmarks are advisory.** A regression that halves throughput will not fail
  a build. The alternative — timing assertions on shared runners — fails builds
  for reasons unrelated to the change, and gets deleted rather than fixed.
- **The benchmark measures one machine.** Linux and macOS numbers do not exist.

## Alternatives considered

**Reformat the whole tree in one commit.** Leaves no gap and is the tidiest end
state. Rejected for this phase: it rewrites 51 files across seven frozen phases
for zero behaviour change, inside the release that is meant to prove nothing
changed. It stays available as its own commit, argued on its own terms.

**Drop the format gate entirely.** One line smaller than scoping it, and it
abandons formatting on new code too — which is the code most likely to be
inconsistent, since it has no neighbours to imitate yet.

**Downgrade ruff to the pinned `v0.8.4`.** What debt 24 implied. It turns one
red gate into two.

**`setuptools-scm`, deriving the version from the tag.** Removes the
`web/package.json` duplication problem only by ignoring it, makes the version
unreadable in a source checkout without git metadata, and would put a
`0.1.dev1+g…` string into the text report snapshot on every developer machine.

**Generate the changelog from conventional commits.** Requires a commit-message
convention this project does not have, and produces release notes that restate
`git log` — which the reader can already read.

## Related

- [ADR 0002](0002-hexagonal-architecture.md) — the layer rule `tools/` stays
  outside of
- [ADR 0009](0009-dashboard-and-persistence.md) — `DOCUMENT_VERSION` and the
  refuse-rather-than-migrate rule the version policy inherits
- [ADR 0010](0010-ai-assisted-remediation.md) — `PROMPT_VERSION` and
  `PROMPT_SCHEMA_VERSION`, versioned separately for the same reason
- [Release process](../release.md) · [Performance](../performance.md) ·
  [Limitations](../limitations.md)
