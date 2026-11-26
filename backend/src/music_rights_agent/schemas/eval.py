"""Schema for labeled evaluation cases (backend/evals/cases/*.json)."""

from pydantic import BaseModel, ConfigDict, Field

from music_rights_agent.schemas.report import Check, Verdict
from music_rights_agent.schemas.track import TrackInput


class ExpectedCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Verdict
    key_action: str = Field(min_length=1)
    evidence_file: str | None = None


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    input: TrackInput
    expected: dict[Check, ExpectedCheck]
