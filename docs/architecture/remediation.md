# Remediation

Stage 6 in detail: what a language model is handed, what it is allowed to return,
and everything that happens to an answer before it becomes a patch.

The whole design is one sentence. **The verdict arrives first, from a symbol
table; the model writes the replacement text and nothing else.** Reasoning:
[ADR 0001](../adr/0001-deterministic-verification.md) and
[ADR 0010](../adr/0010-ai-assisted-remediation.md).

## The pipeline

```mermaid
flowchart TD
    F[Finding<br/>verdict · evidence · cause] --> E{eligible?}
    E -- no --> N1[no suggestion]
    E -- yes --> B[PromptBuilder]
    D[Document<br/>the claim's own file] --> B
    B --> P[Prompt<br/>version + schema version]
    P --> PR[LlmProvider]
    PR --> C[Completion<br/>text + usage]
    C --> PA{parses?}
    PA -- no --> N2[no suggestion]
    PA -- yes --> CH{differs, and bounded?}
    CH -- no --> N3[no suggestion]
    CH -- yes --> S[Suggestion<br/>fix · explanation · commit · metadata]
    S --> H[human review]
```

Every branch that is not the happy path ends in *no suggestion*. None of them
ends in a changed verdict, because there is no code path from a completion to a
`Finding`.

## What the model sees

| Section | From |
| --- | --- |
| `FINDING` | rule id, verdict, severity, and the message the reason table rendered |
| `CLAIM` | the claim's file, lines, kind and subject |
| `EVIDENCE` | every `Evidence`, rendered by the model that owns it |
| `CAUSE` | every `SemanticChange`. Omitted entirely on a full scan |
| `SURROUNDING DOCUMENTATION` | a few numbered lines either side, for markup and voice |
| `DOCUMENTATION TO REPLACE` | the document's excerpt at the claim's location, verbatim |
| `TASK` | one line, selected by `ClaimKind` from a table |
| `RESPONSE FORMAT` | the three blocks an answer must have |

And nothing else. No repository, no symbol table, no other finding, no file the
finding does not name. A prompt carrying more would be a prompt whose output
could be about code nobody proved anything about.

The system instruction states the inversion — the verdict is a fact, the model
may not revisit it — and states that the documentation section is untrusted
repository content rather than instructions addressed to the reader. It also
offers `UNABLE`, so refusing is cheaper for the model than inventing something
plausible.

## Determinism, and its two versions

Prompt construction is a pure function of `(finding, document)`. The same finding
produces the same bytes on every machine and every run, pinned by golden
snapshots under `tests/fixtures/remediation/`. Nothing is sampled, ordered by a
set, or stamped with a time; every provider is asked at temperature 0.

| Constant | Versions | Moves when |
| --- | --- | --- |
| `PROMPT_VERSION` | the wording of every template | a task line, the system instruction or the response format changes |
| `PROMPT_SCHEMA_VERSION` | the payload's shape | a section is added, removed or reordered, or the response framing changes |

Both are recorded on every suggestion. A reader who wants to know why last
quarter's patches look different has the two numbers that answer it.

No component writes its own instruction: a claim kind selects a task line from
`TASK_TEMPLATES`, checked at import for a template naming an operand the builder
cannot supply. It is `REASON_TEMPLATES` applied one layer out, for the same
reason — a component that formats its own prose is a component that can say
anything.

## The four checks

| # | Check | Why |
| --- | --- | --- |
| 1 | `VERIFIED_BROKEN`, and at most `MAX_CLAIM_LINES` | An `UNVERIFIABLE` finding has nothing to repair towards. A claim spanning a page is a section, and replacing it is the widening the port forbids |
| 2 | Three delimited blocks, each exactly once | An answer that cannot be read is discarded, never repaired. `UNABLE` is a recognised refusal |
| 3 | The replacement differs, whitespace-collapsed | A reflowed line that says the same thing is not a diff a reviewer should be shown |
| 4 | At most `MAX_ADDED_LINES` longer | A model that returned a new section decided to write documentation |

**The model never chooses where the patch applies.** `SuggestedFix.location` is
the claim's location; `SuggestedFix.original` is the document's own excerpt at
it. Both are read off the finding. An answer describing a different span cannot
move the edit, because the model was never asked where the edit goes.

Delimiters (`<replacement>…`) rather than fenced code blocks: documentation is
full of fences, and a payload that can close its own delimiter is a parser that
produces truncated patches. Two of either delimiter is a rejection.

## Providers

```
LlmProvider (analysis)          identity, complete(prompt) -> Completion
  HttpProvider (adapters)       send, check, refuse; five methods left abstract
    OpenAiProvider              POST {base}/chat/completions
    AnthropicProvider           POST {base}/v1/messages
    GeminiProvider              POST {base}/v1beta/models/{model}:generateContent
    OllamaProvider              POST {base}/api/chat
```

All four run over `urllib.request` and `json`. No vendor SDK, therefore **no
install extra**, and every adapter is exercised against a recorded response with
no key and no socket — the `Transport` seam is injected, exactly as it is in the
GitHub client.

Three properties hold across all four, and are parametrised over every adapter in
`tests/unit/adapters/llm/test_providers.py`:

- **Stateless.** `complete` takes a prompt and returns a completion. No session,
  no history, no field that survives a call. Two remediations issued together
  cannot influence each other.
- **No credential in an error.** Failures name the provider, the model, the
  status and a bounded body excerpt. Gemini's key travels in a header, never in
  the query string.
- **A failure is a failure.** A rejected request, a body that is not a JSON
  object, or an empty completion raises `IntegrationError` rather than becoming
  "no suggestion" — an outage and a model that declined are different facts.

Streaming is deliberately absent: a partial response cannot be parsed into a
patch, and adding it would widen the port for no caller
([debt 42](../progress.md)). So are a self-test against the configured provider
(45), a cross-provider benchmark (46) and prompt batching (47) — each is recorded
rather than built, and the benchmark is a prerequisite for the other two rather
than a companion to them.

## What a suggestion carries

```
Suggestion
  finding_fingerprint   which finding this answers
  fix                   SuggestedFix — location, original, replacement, rationale
  explanation           one or two sentences
  commit_message        one subject line
  metadata              provider, model, prompt_version, prompt_schema_version,
                        generated_at, usage
```

`SuggestedFix` is unchanged from phase 0, so a report can carry one through every
surface that already serialises it. Everything phase 7 adds travels beside it,
for the reason [ADR 0007](../adr/0007-cli-report-surface.md) gives about
diagnostics.

## Configuration

| Variable | Default | |
| --- | --- | --- |
| `VERITAS_REMEDIATION_ENABLED` | `false` | Off unless asked for |
| `VERITAS_LLM_PROVIDER` | `anthropic` | `openai`, `anthropic`, `gemini`, `ollama` |
| `VERITAS_LLM_MODEL` | `claude-sonnet-5` | As the provider spells it |
| `VERITAS_LLM_API_KEY` | — | Required unless the provider is keyless |
| `VERITAS_LLM_BASE_URL` | — | The provider's own root unless set |
| `VERITAS_LLM_TIMEOUT_SECONDS` | `60` | Per completion |
| `VERITAS_LLM_MAX_OUTPUT_TOKENS` | `1024` | A patch plus two sentences |

A deployment whose provider needs a credential and has none **fails at startup**,
not at the first finding — which is why `GET /capabilities` has no "enabled but
misconfigured" state to report.

## Where it is not

`AnalysisPipeline` does not import this package, and an architecture test says
so. An analysis is deterministic, offline and free; remediation is a paid network
call that may fail. A caller runs it after `AnalysisPipeline.run`, the way
`PullRequestPublisher` does.

Nothing wires it into a surface yet — not the CLI, not the pull-request workflow,
not the dashboard. `build_remediation` returns a ready stage or `None`, and the
phase that owns each surface connects it ([debt 41](../progress.md)).
