# Architecture Decision Records

Each record captures one decision that was expensive to make and would be
expensive to reverse: the context that forced it, the alternatives that were
genuinely considered, and the consequences accepted in exchange.

Records are immutable once accepted. A decision that changes gets a new record
that supersedes the old one, so the reasoning behind the original choice stays
readable.

| ID | Decision | Status |
| --- | --- | --- |
| [0001](0001-deterministic-verification.md) | Verification is deterministic; embeddings and LLMs are assistants | Accepted |
| [0002](0002-hexagonal-architecture.md) | Hexagonal core; GitHub is an adapter, and the CLI ships first | Accepted |
| [0003](0003-optional-embeddings.md) | The core install has zero runtime dependencies | Accepted |
| [0004](0004-conservative-symbol-extraction.md) | The symbol table asserts only what it can defend, and reports every gap | Accepted |
| [0005](0005-deterministic-claim-extraction.md) | Extraction reads only what it can defend, and explains every claim it makes | Accepted |
| [0006](0006-verification-evidence-and-abstention.md) | A verdict rests on state, a change explains it, and everything else abstains | Accepted |
| [0007](0007-cli-report-surface.md) | Diagnostics travel beside the report, and the exit code is a verdict | Accepted |
| [0008](0008-github-workflow-integration.md) | The forge is an outer adapter that calls the pipeline and renders its findings | Accepted |
| [0009](0009-dashboard-and-persistence.md) | The dashboard is a second reader, and persistence is an analysis-layer port | Accepted |
| [0010](0010-ai-assisted-remediation.md) | A model drafts the patch, over one standard-library transport | Accepted |
| [0011](0011-release-engineering.md) | Release tooling lives outside the product, and formatting is adopted forward | Accepted |

## Writing a new record

Copy the shape of an existing one. Sections: **Context** (the forces, including
the option you did not take), **Decision** (what is now true), **Consequences**
(good and bad, honestly), **Related**.

A record that lists only benefits is not a decision record — it is marketing.
State the cost.
