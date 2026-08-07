## What this changes

<!-- One paragraph. If it changes what Veritas reports, say which rule and how. -->

## What it asserts, and what it does when it cannot

<!--
The review question for anything that touches a verdict. A rule that guesses
where it should abstain is a false positive, and precision is the product.
Delete this section if the change decides nothing.
-->

## Checks

- [ ] `pytest` · `ruff check .` · `ruff format --check tools tests/unit/tools` · `mypy`
- [ ] Golden snapshots regenerated **and the diff read**, or untouched
- [ ] Documentation updated in this commit, not a later one
- [ ] `CHANGELOG.md` entry under `## [Unreleased]`, if a user would notice

<!--
Frozen phases change only for a critical engineering flaw, argued first. An
unrelated cleanup inside one belongs in its own pull request.
See CONTRIBUTING.md.
-->
