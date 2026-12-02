"""Policy watcher: does the live page of a stored policy snapshot differ from it, and does the
difference matter for AI disclosure or monetization? Informational only, not legal advice.

Code finds the differences (difflib, policy_watch/diff.py); the model judges their relevance
(`ChangeAssessment`); code validates. Nothing here changes a snapshot or the index.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.report import DISCLAIMER

Topic = Literal["ai_disclosure", "monetization"]
SnapshotStatus = Literal["unchanged", "changed", "not_comparable", "error"]


class ChangeAssessment(BaseModel):
    """What the model writes for one changed snapshot."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    # True only if the change alters what a creator must disclose or label about AI use, or the
    # rules for monetization, eligibility or payouts. Wording, dates, layout and navigation
    # changes are not relevant.
    relevant: bool
    topics: list[Topic] = Field(default_factory=list, max_length=2)  # empty if not relevant
    summary: str = Field(min_length=1, max_length=500)  # what changed, in plain words
    reasoning: str = Field(min_length=1, max_length=500)  # why it is or is not relevant
    confidence: Literal["low", "medium", "high"]

    @model_validator(mode="after")
    def _topics_match_relevance(self) -> "ChangeAssessment":
        if self.relevant and not self.topics:
            raise ValueError("a relevant change must name its topics")
        if not self.relevant and self.topics:
            raise ValueError("topics must be empty for a change that is not relevant")
        if len(set(self.topics)) != len(self.topics):
            raise ValueError("topics must not repeat")
        return self


class SectionChange(BaseModel):
    """One passage of a snapshot section that differs from the live page."""

    model_config = ConfigDict(extra="forbid")

    section: str
    # changed: a similar passage is on the page (`after`); removed: nothing similar was found,
    # which can also mean the passage moved or was reworded beyond recognition.
    kind: Literal["changed", "removed"]
    before: str  # the snapshot text (shortened)
    after: str | None = None  # the closest text on the live page (shortened)
    diff: str  # word diff: [-removed words-] {+added words+}


class SnapshotCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str  # policy file name in data/policies
    source: str | None = None
    title: str | None = None
    url: str | None = None
    as_of: str | None = None  # date of the stored snapshot
    status: SnapshotStatus
    # Why there is no comparison (error, not_comparable) or why the assessment is missing.
    note: str | None = Field(default=None, max_length=300)
    # Share of the snapshot's text blocks that were found on the live page (0 to 1).
    found_share: float | None = Field(default=None, ge=0, le=1)
    changes: list[SectionChange] = Field(default_factory=list)
    changes_omitted: int = Field(default=0, ge=0)  # differences beyond the stored ones
    diff_hash: str | None = None  # of the differences; the same hash reuses the earlier assessment
    assessment: ChangeAssessment | None = None
    assessment_reused: bool = False  # taken from the previous check: the differences are the same


class PolicyCheckSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    unchanged: int
    changed: int
    relevant: int  # changed snapshots the model judged relevant
    not_comparable: int
    errors: int


class PolicyCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_id: str
    created_at: datetime
    finished_at: datetime
    model: str
    summary: PolicyCheckSummary
    snapshots: list[SnapshotCheck]
    cost_usd: float | None = None  # as reported by OpenRouter; None = not reported
    # Informational: a relevant change still needs a human to read the page and, if it holds, to
    # update the snapshot and re-ingest by hand (the watcher never does).
    disclaimer: Literal["Not legal advice."] = DISCLAIMER
