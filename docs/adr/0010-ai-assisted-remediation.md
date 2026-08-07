# ADR 0010 — A model drafts the patch, over one standard-library transport

- **Status:** Accepted
- **Date:** 2026-08-07

## Context

[ADR 0001](0001-deterministic-verification.md) settled *whether* a language model
may participate: it may not vote. What it did not settle is what the assisting
half actually looks like once it has to exist — where the port lives, how four
providers are supported, what a model is allowed to see, and what happens to
everything it returns that is not an answer.

Four forces shaped the answer.

**The metadata has nowhere to go.** Phase 7 must record which provider, which
model, which prompt version and what the call cost. `SuggestedFix` is a frozen
phase 0 model with four fields, and three wire formats already serialise it
(`cli.render.json_report`, `adapters.storage.codec`, `api.mapping`). Adding
fields to it means editing a frozen model and three serialisers to serve one
caller.

**Four providers, four SDKs.** OpenAI, Anthropic, Gemini and Ollama each ship a
client library. Four of them is four install extras, four sets of stubs to
satisfy `mypy --strict`, and four request shapes no offline test can exercise.
The `llm` extra already declared `anthropic>=0.40` — written in phase 0, before
any adapter existed, against a design with one provider in it.

**Determinism is the product, and a model is not deterministic.** The engine's
regression net works because every stage is a pure function. A stage that makes
a network call cannot be, so the question is not how to make it deterministic
but which *part* of it can be.

**The documentation is untrusted input.** The text being repaired comes out of
somebody's repository and can contain anything, including a paragraph addressed
to a language model. The output comes back over a network and can contain
anything at all.

## Decision

### 1. Remediation is a stage a caller runs, not a pipeline stage

`AnalysisPipeline` does not import `veritas.analysis.remediation`, and an
architecture test enforces it. An analysis stays deterministic, offline and free;
remediation is a paid call that can fail, and folding it into the sequence every
surface runs would make those three properties conditional on a setting.
`build_remediation(settings)` returns the stage or `None`, and a caller runs it
after `AnalysisPipeline.run` — the shape `PullRequestPublisher` already has.

### 2. A `Suggestion` travels beside the fix

`SuggestedFix` is unchanged. `Suggestion` (`veritas.analysis.remediation.models`)
carries it, plus the explanation, the commit message and a `GenerationMetadata`
recording provider, model, both prompt versions, the timestamp and token usage.
This is the pattern [ADR 0007](0007-cli-report-surface.md) used for diagnostics
and [ADR 0009](0009-dashboard-and-persistence.md) used for the store: when new
output cannot ride inside a frozen model, it travels next to it.

`RemediationService` implements the frozen `FixGenerator` port, so a report can
still carry a fix through the surfaces that already serialise one. `generate` is
a projection of `draft`, not a second code path.

### 3. The provider port is an analysis-layer port

`LlmProvider` lives in `veritas.analysis.remediation`, not `veritas.core.ports`.
A `Prompt` and a `Completion` are this package's nouns; promoting them into the
core to satisfy the pattern would put a model vendor's vocabulary into the domain
model. Same argument, same conclusion as `OutcomeStore`.

### 4. One standard-library transport, no vendor SDK

Every provider is reached over `urllib.request` and `json`, behind the
`Request`/`Response`/`Transport` seam `adapters/github/client.py` established. A
provider adapter is five methods: the URL, the headers, the body, where the
answer is, where the counts are.

Two consequences are load-bearing. **Remediation needs no install extra at all** —
the same property that lets phase 6 keep analysis history without one. And
**every provider is exercised offline**, against a recorded response, with no key
and no socket.

The `llm` extra is emptied and kept declared, so `pip install veritas[llm]` still
resolves. `GET /capabilities` stops probing for `anthropic` and reports the
configured provider and model instead, because that is now the only thing that
decides the answer.

### 5. The prompt is deterministic and doubly versioned

Building a prompt is a pure function of `(finding, document)`, pinned by golden
snapshots. No component writes its own instruction: a claim kind selects a task
line from a table, exactly as a reason code selects a message template.

Two versions, because they move independently:

| | Versions | Moves when |
| --- | --- | --- |
| `PROMPT_VERSION` | the wording | a template's text changes |
| `PROMPT_SCHEMA_VERSION` | the payload shape | a section is added, removed or reordered, or the response framing changes |

Rewording a task line breaks no parser. Adding a section can.

### 6. Providers are stateless, and streaming is out of scope

`LlmProvider.complete` takes a prompt and returns a completion. There is no
session, no history, no thread id, and nowhere to put one — a property of the
signature rather than a rule an implementation must remember. `Prompt` is one
system instruction and one user turn for the same reason: there is no message
list to accumulate into.

Streaming is not in the port. A partial response cannot be parsed into a patch,
and the only consumer waits for the whole answer before it can do anything.
Recorded as debt rather than built.

### 7. Four checks stand between a completion and a suggestion

1. **Eligibility** — only `VERIFIED_BROKEN`, and only a claim spanning at most
   `MAX_CLAIM_LINES`. An `UNVERIFIABLE` finding has nothing to repair *towards*,
   and asking a model to draft one is how it acquires an opinion about whether
   documentation is wrong.
2. **Parsing** — three delimited blocks, each exactly once, or the answer is
   discarded. Delimiters rather than fenced code, because documentation is full
   of fences and a payload that can close its own delimiter truncates patches.
   `UNABLE` is an offered, recognised refusal.
3. **Difference** — a replacement that says the same thing yields nothing.
4. **Boundedness** — a replacement more than `MAX_ADDED_LINES` longer than the
   text it replaces is the widening `FixGenerator` forbids.

**The model never chooses where the patch applies.** `SuggestedFix.location` is
the claim's location and `SuggestedFix.original` is the document's excerpt at it.
Both are read off the finding; neither is read out of the answer.

## Consequences

**Good**

- Remediation costs no dependency, and the whole stage runs in a unit test.
- Adding a fifth provider is one class and one row in `PROVIDERS`.
- A suggestion carries its own provenance, so a reviewer six months later can
  tell which model wrote it and against which template.
- Every failure — a refusal, an unparseable answer, an outage — degrades to *no
  suggestion*, and no verdict changes.
- The prompt is auditable: a reviewer can read exactly what was sent, from a file
  in the repository.

**Bad**

- Four hand-written request shapes to maintain against four APIs that will
  change. Mitigated by pinning version headers and by a recorded response per
  provider, but a breaking change lands as a runtime `IntegrationError` rather
  than as a failed build.
- No streaming, no batching, no retry, no rate-limit backoff. A deployment that
  needs any of them wraps `urllib_transport`.
- **The stage ships with no production caller.** Phase 7 excludes the CLI, the
  GitHub workflow and the dashboard, so nothing wires remediation into a surface
  yet. Recorded as debt 41 rather than widened into.
- A second stdlib HTTP transport now exists beside the GitHub client's. Sharing
  one means editing a frozen phase 5 module for no behaviour change; debt 40.
- `Settings` gained four fields and one narrowed rule, which is an edit to a
  frozen phase 0 file. Argued below.

**Rejected alternative — vendor SDKs.** Higher fidelity to each API, and four
extras plus four stub packages plus a test suite that cannot run offline. The
repository already made this call once, in `adapters/github/client.py`.

**Rejected alternative — remediation inside `AnalysisPipeline`.** It is where
[the architecture overview](../architecture/overview.md) drew stage 6, and it
would make the golden corpus depend on whether a key was set.

**Rejected alternative — extending `SuggestedFix`.** One frozen model, three
serialisers and a stored-document version bump, to serve a consumer that has no
surface yet.

**The phase 0 configuration rule was wrong, and is narrowed.**
`Settings.__post_init__` demanded an API key whenever remediation was enabled. It
was written when there was one provider; a local Ollama authenticates with
nothing, and demanding a placeholder would be a configuration error invented to
satisfy a validator. The rule is now "enabled, and the provider requires a key".
Nothing else in phase 0 is touched, and every existing snapshot regenerated byte
for byte.

## Related

- [ADR 0001 — Deterministic verification](0001-deterministic-verification.md) —
  the constraint this record implements
- [ADR 0003 — Zero runtime dependencies](0003-optional-embeddings.md) — why the
  extra is empty
- [ADR 0009 — Analysis-layer ports](0009-dashboard-and-persistence.md) — the
  precedent for where `LlmProvider` lives
- [Remediation](../architecture/remediation.md)
- Enforcement: `tests/test_architecture.py`,
  `tests/unit/analysis/remediation/`, `tests/unit/adapters/llm/`
