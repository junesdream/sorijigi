"""Human review input: the value a reviewer sends to resume the paused graph."""

from enum import StrEnum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from music_rights_agent.schemas.report import Verdict
from music_rights_agent.schemas.track import Platform

# Validation context of ReviewDecision: the checks of the report that were stopped or failed.
FAILED_CHECKS = "failed_checks"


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

    @model_validator(mode="after")
    def _failed_checks_need_a_reason(self, info: ValidationInfo) -> "ReviewDecision":
        """Approving (or editing) a report with a stopped or failed check needs a reason, like an
        override does. A check that is overridden has its own reason in the override note; the
        license check cannot be overridden. Without context (body validation of the API) this
        passes; human_review validates again with the report's failed checks."""
        failed = (info.context or {}).get(FAILED_CHECKS) or []
        overridden = {o.platform.value for o in self.overrides}
        open_checks = [name for name in failed if name not in overridden]
        if self.action is not ReviewAction.REJECT and open_checks and not self.comment:
            raise ValueError(
                f"the report has stopped or failed checks ({', '.join(open_checks)}): "
                "approving needs a reason in the comment"
            )
        return self

    @model_validator(mode="after")
    def _edit_needs_a_comment(self) -> "ReviewDecision":
        """An override needs a comment, like a reject. It comes in addition to the rules above
        and is checked after them, so a failed check that is not overridden is named first."""
        if self.action is ReviewAction.EDIT and not self.comment:
            raise ValueError("action 'edit' (an override) needs a reason in the comment")
        return self
