"""Schema for labeled evaluation cases (backend/evals/cases/*.json)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.report import Check, Finding, Monetization, Verdict
from music_rights_agent.schemas.track import TrackInput


class ExpectedCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Verdict
    key_action: str = Field(min_length=1)
    evidence_file: str | None = None
    expected_monetization: Monetization | None = None
    # "draft" = proposed from the snapshots, not yet confirmed by a human.
    monetization_label_status: Literal["draft", "confirmed"] | None = None

    @model_validator(mode="after")
    def _status_needs_label(self) -> "ExpectedCheck":
        if (self.expected_monetization is None) != (self.monetization_label_status is None):
            raise ValueError("expected_monetization and monetization_label_status go together")
        return self


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    input: TrackInput
    expected: dict[Check, ExpectedCheck]


class FindingRecord(BaseModel):
    """One check of one run as saved by `run_cases.py --output` (the full finding text)."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    run: int = Field(ge=1)  # 1-based
    check: Check
    finding: Finding
    # The error of a check that was stopped or failed (its finding is then a placeholder).
    error: str | None = None


class EvalOutput(BaseModel):
    """The parts of a `run_cases.py --output` file that evals/judge.py reads. Files written
    before the finding text was saved have no `findings` and are rejected."""

    model_config = ConfigDict(extra="ignore")

    model: str
    retrieval: str = "agent"
    cases: dict[str, TrackInput]
    findings: list[FindingRecord]
