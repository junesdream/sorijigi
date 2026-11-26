"""Output schema: the sourced assessment per check (license + each target platform)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.track import Platform, TrackInput

# "license" = the AI tool's terms; every other check is one target platform.
Check = Literal["license"] | Platform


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
    citations: list[Citation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _cited(self) -> "Finding":
        if self.verdict is not Verdict.UNCLEAR and not self.citations:
            raise ValueError("a decided verdict needs at least one citation")
        return self


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track: TrackInput
    findings: list[Finding]
    disclaimer: str = "Not legal advice."
