"""LLM-as-judge output (evals/judge.py): is a finding grounded in the text it cites?"""

from pydantic import BaseModel, ConfigDict, Field


class JudgeVerdict(BaseModel):
    """The judge's answer for one finding. It never sees the expected labels.

    The decision (verdict, monetization, actions, conditions) and the reasoning text are judged
    apart: a finding can decide correctly from its quotes and still word its reasoning loosely."""

    model_config = ConfigDict(extra="forbid")

    decision_grounded: bool = Field(
        description="True if the verdict, the monetization value, the required actions and the "
        "monetization conditions are supported by the cited policy text. Conclusions drawn from "
        "the cited text together with the track facts are allowed."
    )
    reasoning_grounded: bool = Field(
        description="True if the reasoning and the notes state nothing that neither the cited "
        "policy text nor the track data supports."
    )
    unsupported_claims: list[str] = Field(
        default_factory=list,
        description="Each concrete claim in the reasoning or the notes that neither the cited "
        "text nor the track data supports, one short sentence each. Empty if there is none.",
    )
    quotes_relevant: bool = Field(
        description="True if the cited quotes are about what the verdict and the monetization "
        "rest on; false if they are about something else."
    )
    reason: str = Field(min_length=1, max_length=600, description="Short reason, 1-3 sentences.")


class JudgedFinding(BaseModel):
    """The judge's answer for one finding of a `run_cases.py --output` file."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    run: int
    check: str
    judge: JudgeVerdict | None = None  # None if the judge call failed (see `error`)
    error: str | None = None
    cost_usd: float | None = None  # as reported by OpenRouter, never estimated


class JudgeReport(BaseModel):
    """What `evals/judge.py --output` writes."""

    model_config = ConfigDict(extra="forbid")

    judge_model: str
    source_file: str
    source_model: str  # the agent model that produced the findings
    retrieval: str
    skipped_stopped_checks: int  # findings of stopped or failed checks are not judged
    summary: dict[str, float | int]
    results: list[JudgedFinding]
