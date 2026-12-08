"""Output schemas: per-check findings from the LLM and the aggregated, reviewable report."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.json_schema import SkipJsonSchema

from music_rights_agent.schemas.track import Platform, TrackInput
from music_rights_agent.schemas.usage import NodeUsage

# "license" = the AI tool's terms; every other check is one target platform.
Check = Literal["license"] | Platform


# May the track earn money on the platform (platform checks) / may the tool output be used
# commercially with this plan (license check)? Judged by the LLM from retrieved policy text only.
Monetization = Literal["allowed", "conditional", "not_allowed", "unclear"]

# One duty that the policy text attaches to earning money: a short sentence in the model's own
# words, based on a cited quote (the verbatim text goes in `citations`). A longer entry is
# rejected and the model must answer again, so the limit is part of the schema it sees.
CONDITION_MAX_LENGTH = 300
Condition = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=CONDITION_MAX_LENGTH),
    Field(description="One short sentence in your own words, not a pasted quote."),
]
CHECK_ERROR_MAX_LENGTH = 300  # CheckResult.error; run_check cuts its message to this


class Verdict(StrEnum):
    ALLOWED = "allowed"
    ALLOWED_WITH_CONDITIONS = "allowed_with_conditions"
    NOT_ALLOWED = "not_allowed"
    UNCLEAR = "unclear"


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(min_length=1)
    file: str = Field(min_length=1)
    url: str = Field(min_length=1)
    quote: str = Field(min_length=1)


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check: Check
    verdict: Verdict
    required_actions: list[str] = Field(default_factory=list)
    reasoning: str = Field(min_length=1)
    monetization: Monetization
    monetization_note: str = Field(min_length=1, max_length=500)
    # Ongoing duties the text attaches to earning, each based on a quote in `citations`.
    # The code checks the consistency with `monetization` and may only downgrade (graph/checks.py).
    monetization_conditions: list[Condition] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    # Set by code, never by the model (hidden from its schema): what the model said before the
    # code changed `monetization` / `verdict`.
    original_monetization: SkipJsonSchema[Monetization | None] = None
    original_verdict: SkipJsonSchema[Verdict | None] = None

    @model_validator(mode="after")
    def _cited(self) -> "Finding":
        if self.verdict is not Verdict.UNCLEAR and not self.citations:
            raise ValueError("a decided verdict needs at least one citation")
        if self.monetization != "unclear" and not self.citations:
            raise ValueError("a decided monetization needs at least one citation")
        if self.monetization_conditions and not self.citations:
            raise ValueError("monetization conditions need at least one citation")
        return self


DISCLAIMER = "Not legal advice."


class ReportStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"


class Evidence(BaseModel):
    """One verified quote, with the snapshot it comes from (taken from the index metadata)."""

    model_config = ConfigDict(extra="forbid")

    source: str | None
    file: str
    url: str
    quote: str
    as_of: str | None


class CheckResult(BaseModel):
    """One check in the report: the LLM finding as is, plus the human review fields."""

    model_config = ConfigDict(extra="forbid")

    check: Check
    verdict: Verdict
    obligations: list[str] = Field(default_factory=list)
    # LLM judgement from the policy text (see Monetization) ...
    monetization: Monetization
    monetization_note: str
    monetization_conditions: list[str] = Field(default_factory=list)
    original_monetization: Monetization | None = None  # the model's value, if code changed it
    model_verdict: Verdict | None = None  # the model's verdict, if code changed it
    # ... and the user's input flag (did they want to monetize?), shown side by side.
    intended_monetization: bool
    reasoning: str
    evidence: list[Evidence] = Field(default_factory=list)
    # Set when the check was stopped, failed or not run (budget): the verdict is then a placeholder
    # ("unclear") and approving the report needs a reason (schemas/review.py). A short message
    # (error type and a fixed text), never the raw exception text: that is only in the log.
    error: str | None = Field(default=None, max_length=CHECK_ERROR_MAX_LENGTH)
    original_verdict: Verdict | None = None
    overridden_by_human: bool = False
    reviewer_note: str | None = None


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track: TrackInput
    checks: list[CheckResult] = Field(default_factory=list)
    # policy file -> as_of date of the snapshot that was cited
    policy_as_of: dict[str, str] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    # Usage as reported by OpenRouter. total_cost_usd is None when no node reported a cost;
    # cost_complete is False when at least one node reported none (total is then a lower bound).
    usage: list[NodeUsage] = Field(default_factory=list)
    total_tokens_in: int = 0
    total_tokens_out: int = 0
    total_cost_usd: float | None = None
    cost_complete: bool = True
    disclaimer: Literal["Not legal advice."] = DISCLAIMER
    status: ReportStatus = ReportStatus.DRAFT
    reviewer_comment: str | None = None
    reviewed_at: datetime | None = None
