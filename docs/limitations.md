# Limitations

What Veritas 1.0 does not do, in one place, so that nobody has to discover it
from a run that produced nothing.

Every entry here is deliberate and recorded. The reasoning — the forces, the
option not taken, and what the gap costs — is in the
[debt register](progress.md#technical-debt); this page is the reader's index
into it, not a second account of it.

The organising principle is [ADR 0001](adr/0001-deterministic-verification.md):
**Veritas would rather say nothing than say something it cannot defend.** Most
limits below are that trade being paid.

## Coverage

**Python only.** No other language has a symbol table, so documentation about
any other language cannot be verified. `.pyi` stubs are not parsed
([6](progress.md#6-pyi-stubs-are-not-parsed--unscheduled)); a typed library
whose real signatures live in stubs is checked against the implementation's.

**Documented CLI flags are never verified.** `SymbolKind.CLI_FLAG` and
`ClaimKind.CLI_FLAG` both exist and nothing produces either; such a claim comes
back `V000-unverifiable` naming the kind
([5](progress.md#5-cli-flags-are-neither-extracted-nor-verified--unscheduled)).

**Routes need their handler named beside them.** `POST /v1/users` is not a
dotted symbol reference, so where documentation does not name the handler the
route becomes a diagnostic rather than a claim — which is most real
documentation ([9](progress.md#9-routes-documented-without-a-handler-are-not-claimed--unscheduled)).
Where a route *is* claimed, matching is exact string equality: `GET /widgets/`
does not match `GET /widgets`
([15](progress.md#15-route-matching-is-exact-string-equality--unscheduled)).

**The Markdown reader is a subset.** Indented code blocks, setext headings, HTML
blocks and code spans wrapped across a line break are not recognised
([11](progress.md#11-the-markdown-scanner-is-a-subset--unscheduled)).

**Behavioural prose is unverifiable by construction.** "This function is
thread-safe" is not decidable from an AST. Veritas says so in the verdict rather
than guessing, and `Finding.__post_init__` makes a `VERIFIED_BROKEN` prose claim
impossible.

**A module's `__all__` does not affect what resolves.** Documentation writing
`mypkg.Client` for a symbol whose qualified name is `mypkg.client.Client`
resolves to nothing and abstains
([4](progress.md#4-__all__-does-not-affect-publicity--unscheduled)).

**Two parameters documented on one line produce one claim.** NumPy's
`rows, scale : int` loses one
([10](progress.md#10-claim-identity-does-not-distinguish-target--phase-0-if-ever)).

**One contradiction is reported per signature claim.** Fixing a renamed keyword
may reveal a second finding on the same line on the next push
([14](progress.md#14-a-signature-claim-reports-one-contradiction--unscheduled)).

## Surfaces

**`veritas analyze` reads one revision.** It builds a `LocalSourceProvider` and
passes no base, so every command-line run is a full scan: `V006` (deleted
symbol) and `V008` (broken example) abstain, and no finding carries the
`because:` line. The git provider that would fix this exists and the CLI does
not use it ([17](progress.md#17-the-cli-cannot-compare-two-revisions--partly-closed-in-phase-5)).
There is also no `--repository` flag, so a report is identified by the directory
name ([20](progress.md#20-the-repository-is-named-after-a-directory--partly-closed-in-phase-5)).

**`--include` matches a string prefix, not a path prefix.** `--include src`
also matches `srcgen/`. An over-broad selection, never a wrong verdict
([21](progress.md#21---include-matches-a-string-prefix-not-a-path-prefix--unscheduled)).

**On a pull request, the central case gets a summary rather than a comment.**
GitHub accepts an inline comment only inside a diff hunk, and *code changed,
documentation elsewhere went stale* is by definition outside it. Nothing is
dropped; it reaches the check-run summary instead
([25](progress.md#25-the-common-case-gets-a-summary-not-a-comment--unscheduled)).

**The dashboard requests full scans only**, so its own analyses are strictly
weaker than the ones a pull request produces
([33](progress.md#33-the-dashboard-cannot-ask-for-a-comparison--unscheduled)), and
its explorer state is not in the URL
([37](progress.md#37-the-explorers-state-is-not-in-the-url--unscheduled)).

**Remediation is reachable and unwired.** `build_remediation` returns a working
stage and no surface calls it: the CLI does not draft fixes, the pull request
does not attach them, and the dashboard reports the capability without showing
one ([41](progress.md#41-remediation-has-no-production-caller--the-phase-that-reopens-a-surface)).
A drafted suggestion also cannot be stored
([48](progress.md#48-a-suggestion-cannot-be-stored--the-phase-that-closes-debt-41)) and
nothing caps how many a run may draft
([44](progress.md#44-remediation-has-no-budget--unscheduled)).

## Operations

**No authentication anywhere.** The dashboard binds `127.0.0.1` so that exposing
it is a decision an operator has to make. There is no multi-tenancy and no
billing. See [security](security.md).

**Veritas cannot obtain a repository.** It reads a checkout that already exists;
nothing clones or fetches
([27](progress.md#27-veritas-cannot-obtain-a-repository--unscheduled)). It also
cannot authenticate as a GitHub App
([26](progress.md#26-the-app-cannot-authenticate-as-an-app--unscheduled)).

**The workflow has no configuration.** Gating, path restriction and the API root
exist as code and nothing sets any of them
([32](progress.md#32-the-workflow-has-no-configuration--unscheduled)), and there
is no configuration file at all — every setting is a `VERITAS_*` environment
variable ([19](progress.md#19-renderers-have-no-colour-and-the-cli-has-no-configuration-file--unscheduled)).

**`VERITAS_ANALYSIS_TIMEOUT_SECONDS` is read and not enforced.** The only bound
on a pathological repository is `VERITAS_MAX_FILE_BYTES`, and the recourse is
`Ctrl-C` ([18](progress.md#18-analysis_timeout_seconds-is-still-unenforced--unscheduled)).

**Publishing to a pull request is not atomic.** Comments are posted before the
check run is created; a failure between the two is corrected by the next push
([31](progress.md#31-delivery-is-not-atomic--unscheduled)).

**Storage is one SQLite file with one writer**, no migrations, and its
concurrency claims are argued rather than demonstrated
([39](progress.md#39-concurrent-access-to-the-store-is-asserted-sequentially--unscheduled)).
Finding queries are executed in Python over one decoded analysis, so a large
analysis pays for all of its findings to show fifty
([35](progress.md#35-findings-are-filtered-in-python-over-one-loaded-analysis--unscheduled)).

## Evidence about Veritas itself

**The golden corpus is specified and empty.** `tests/fixtures/corpus/` defines
the shape of a precision measurement and contains no cases, so the precision the
design is built around is argued from the rules and their abstentions rather
than measured over a corpus. The regression net that does exist is substantial —
two and a half thousand tests, and snapshots pinning extraction, comparison,
verification, both CLI formats, both GitHub renderings, seven API responses and
two prompts — but it is not the same claim.

**Performance is measured on one machine, for the first time in this release.**
The numbers in [performance](performance.md) are evidence about that machine and
nothing else. A pull request still indexes both revisions in full
([29](progress.md#29-a-pull-request-indexes-the-whole-repository-twice--unscheduled)).

**Provider quality is unmeasured.** There is no benchmark of latency, cost or
answer quality across the four providers, and no corpus of broken findings with
known-good patches. The defaults are reasonable rather than evidenced
([46](progress.md#46-provider-behaviour-is-unmeasured--unscheduled)), and a
provider changing its API shape will not fail a build
([43](progress.md#43-provider-apis-drift-and-the-build-will-not-notice--unscheduled)).

**Formatting is enforced from 1.0 onward, not retroactively.** `ruff format`
runs over `tools/` and `tests/unit/tools/`; 51 files written before formatter
adoption are excluded, and reformatting them is a separate approved commit
([24](progress.md#24-formatting-is-adopted-forward-from-phase-8--repository-wide-adoption-deferred)).

**Publication to PyPI has never been exercised.** The release workflow builds,
verifies and attaches artefacts; its publish job is guarded by an environment
and has never run.
