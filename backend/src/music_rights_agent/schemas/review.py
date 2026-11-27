"""Human review input: the value a reviewer sends to resume the paused graph."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from music_rights_agent.schemas.report import Verdict
from music_rights_agent.schemas.track import Platform


class ReviewAction(StrEnum):
    APPROVE = "approve"
    EDIT = "edit"
    REJECT = "reject"


class VerdictOverride(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    platform: Platform
    verdict: Verdict
    # The reason for the override: required, and not just whitespace (stripped before the check).
    note: str = Field(min_length=1, max_length=1000)


class ReviewDecision(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{"action": "approve", "comment": "Looks right."}]},
    )

    action: ReviewAction
    overrides: list[VerdictOverride] = Field(default_factory=list, max_length=len(Platform))
    comment: str | None = Field(default=None, max_length=2000)

    @field_validator("comment")
    @classmethod
    def _blank_comment_is_none(cls, value: str | None) -> str | None:
        return value or None  # whitespace-only is stripped to "" first

    @model_validator(mode="after")
    def _consistent(self) -> "ReviewDecision":
        if self.action is ReviewAction.EDIT and not self.overrides:
            raise ValueError("action 'edit' needs at least one override")
        if self.action is ReviewAction.REJECT and not self.comment:
            raise ValueError("action 'reject' needs a reason in the comment")
        if self.action is not ReviewAction.EDIT and self.overrides:
            raise ValueError("overrides are only allowed with action 'edit'")
        platforms = [o.platform for o in self.overrides]
        if len(platforms) != len(set(platforms)):
            raise ValueError("each platform can be overridden only once")
        return self
