"""Schemas of the policy watcher eval: a labeled diff case and the result of one assessment."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.policy_watch import Topic


class PolicyWatchCase(BaseModel):
    """One synthetic difference. `before` is a real passage of the snapshot `file` (checked by
    the eval); `after` is the edited text a live page could show. The label is ours."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    file: str = Field(min_length=1)  # policy file in data/policies
    section: str = Field(min_length=1)  # the "##" section of the passage
    before: str = Field(min_length=25)  # the passage as stored (cleaned text, as diff.py reads it)
    after: str = Field(min_length=1)  # the same passage with the change
    relevant: bool  # label: does the change matter for AI disclosure or monetization?
    topics: list[Topic] = Field(default_factory=list, max_length=2)  # label; empty if not relevant
    category: str = Field(min_length=1)  # kind of edit (must_to_may, date, typo, ...)
    rationale: str = Field(min_length=1)  # why the label is what it is

    @model_validator(mode="after")
    def _consistent(self) -> "PolicyWatchCase":
        if self.before == self.after:
            raise ValueError("before and after must differ")
        if self.relevant != bool(self.topics):
            raise ValueError("a relevant case names its topics, an irrelevant one none")
        if len(set(self.topics)) != len(self.topics):
            raise ValueError("topics must not repeat")
        return self


class AssessmentResult(BaseModel):
    """What the model said about one case in one run (error set = no answer)."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    run: int = Field(ge=1)
    label_relevant: bool
    label_topics: list[Topic]
    predicted_relevant: bool | None = None  # None: the call failed
    predicted_topics: list[Topic] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"] | None = None
    summary: str | None = None
    reasoning: str | None = None
    error: str | None = None
    cost_usd: float | None = None  # as reported by OpenRouter; None = not reported
