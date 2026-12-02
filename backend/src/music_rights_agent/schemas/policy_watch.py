"""Policy watcher: does the live page of a stored policy snapshot differ from it, and does the
difference matter for AI disclosure or monetization? Informational only, not legal advice.

Code finds the differences (difflib, policy_watch/diff.py); the model judges their relevance
(`ChangeAssessment`); code validates. A human then accepts or dismisses each relevant change
(`PolicyReview`). Nothing here changes a snapshot or the index.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from music_rights_agent.schemas.report import DISCLAIMER

Topic = Literal["ai_disclosure", "monetization"]
SnapshotStatus = Literal["unchanged", "changed", "not_comparable", "error"]
CheckStatus = Literal["running", "done", "error"]
Decision = Literal["accept", "dismiss"]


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


class ChangeDecision(BaseModel):
    """A person's decision on one relevant change (input of POST /policy-checks/{id}/review)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    file: str = Field(min_length=1, max_length=200)  # policy file name of the snapshot
    # accept: the change is real, so runs whose approved report cites this file need a recheck;
    # dismiss: it does not matter (nothing is marked).
    decision: Decision
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def _blank_note_is_none(cls, value: str | None) -> str | None:
        return value or None


class PolicyReview(BaseModel):
    """Body of POST /policy-checks/{check_id}/review: decisions for relevant changes."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"decisions": [
            {"file": "spotify_ai_policy.md", "decision": "accept", "note": "Read the page."}
        ]}]},
    )

    decisions: list[ChangeDecision] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _one_decision_per_file(self) -> "PolicyReview":
        files = [d.file for d in self.decisions]
        if len(files) != len(set(files)):
            raise ValueError("each file can be decided only once")
        return self


class ChangeReview(BaseModel):
    """The stored decision of a person on one relevant change. It is final."""

    model_config = ConfigDict(extra="forbid")

    decision: Decision
    note: str | None = None
    decided_at: datetime
    runs_marked: list[str] = Field(default_factory=list)  # run ids marked `needs_recheck`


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
    # Set by a person (never by the model). The same differences in a later check keep it.
    review: ChangeReview | None = None


class PolicyCheckSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int
    unchanged: int
    changed: int
    relevant: int  # changed snapshots the model judged relevant
    not_comparable: int
    errors: int


class PolicyCheck(BaseModel):
    """One check. It is created as `running` (POST answers with it) and finished in the
    background; poll GET /policy-checks/{check_id} until `status` is `done` or `error`."""

    model_config = ConfigDict(extra="forbid")

    check_id: str
    status: CheckStatus = "done"
    created_at: datetime
    finished_at: datetime | None = None  # None while running
    model: str
    summary: PolicyCheckSummary | None = None  # None until the check is done
    snapshots: list[SnapshotCheck] = Field(default_factory=list)
    cost_usd: float | None = None  # as reported by OpenRouter; None = not reported
    error: str | None = None  # why the whole check failed (status `error`), in a fixed text
    # Informational: a relevant change still needs a human to read the page and, if it holds, to
    # update the snapshot and re-ingest by hand (the watcher never does).
    disclaimer: Literal["Not legal advice."] = DISCLAIMER
