"""What a finding looks like on the wire.

Two shapes, because a table and a detail page want different things. A findings
table renders fifty rows and needs a location, a verdict and a sentence;
:class:`FindingRowOut` carries exactly that, flattened, so a page of fifty is not
a page of fifty nested claim objects. :class:`FindingOut` is the whole finding,
and it is what the detail page asks for one at a time.

The four fields the product leads with - claim, evidence, reason, verdict - are
all on :class:`FindingOut` and all read off the model. Nothing here composes a
sentence about anybody's code.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import Field

from veritas.api.schemas.common import LocationOut, Schema

__all__ = [
    "ChangeOut",
    "ClaimOut",
    "EvidenceOut",
    "FindingOut",
    "FindingRowOut",
    "ParameterOut",
    "SignatureOut",
    "SuggestedFixOut",
]


class ParameterOut(Schema):
    """One parameter of a documented call signature."""

    name: str
    kind: str
    position: int
    annotation: str | None = None
    default: str | None = Field(
        default=None,
        description="Source text of the default. `null` means required - a literal "
        '`None` default arrives as the string `"None"`.',
    )


class SignatureOut(Schema):
    """A call signature as the documentation wrote it."""

    parameters: Sequence[ParameterOut]
    return_annotation: str | None = None
    is_async: bool = False
    rendered: str = Field(description="The signature as source text.")


class ClaimOut(Schema):
    """The documentation assertion a finding examined."""

    kind: str
    subject: str
    target: str | None = None
    asserted_value: str | None = None
    asserted_signature: SignatureOut | None = None
    raw_text: str = Field(description="The documentation text, verbatim.")
    confidence: float = Field(
        description="How sure extraction is that it read the documentation correctly. "
        "Never how likely the documentation is to be wrong."
    )
    is_deterministic: bool
    location: LocationOut
    describes: str = Field(description="One-line rendering of what is asserted.")


class EvidenceOut(Schema):
    """A citation from the code that supports a verdict."""

    summary: str
    expected: str | None = None
    actual: str | None = None
    location: LocationOut
    describes: str


class ChangeOut(Schema):
    """The edit that made a claim false, when a base revision was compared."""

    kind: str
    qualified_name: str
    target: str | None = None
    before: str | None = None
    after: str | None = None
    previous_qualified_name: str | None = None
    is_breaking: bool
    location: LocationOut | None = None
    describes: str


class SuggestedFixOut(Schema):
    """A proposed rewrite of the documentation, never of the code."""

    original: str
    replacement: str
    rationale: str
    location: LocationOut


class FindingRowOut(Schema):
    """One row of a findings table: flat, sortable, and enough to decide on."""

    id: str = Field(description="`{analysis_id}:{fingerprint}`. Addresses one finding.")
    analysis_id: str
    fingerprint: str
    rule_id: str
    verdict: str
    severity: str
    message: str
    is_actionable: bool
    claim_kind: str
    subject: str
    path: str
    start_line: int
    location_label: str
    evidence_count: int
    change_count: int
    has_suggested_fix: bool


class FindingOut(Schema):
    """One finding, whole."""

    id: str
    analysis_id: str
    fingerprint: str
    rule_id: str
    verdict: str
    severity: str
    message: str
    is_actionable: bool
    claim: ClaimOut
    evidence: Sequence[EvidenceOut]
    changes: Sequence[ChangeOut]
    suggested_fix: SuggestedFixOut | None = None
