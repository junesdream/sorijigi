"""Schema for labeled evaluation cases (backend/evals/cases/*.json)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.report import Check, Monetization, Verdict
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
