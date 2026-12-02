"""Upload pack: per platform an AI-disclosure text and an upload checklist, from the final report.

The model writes an `UploadPackDraft`; code verifies that every item points at a real finding
of the report (upload_pack/verify.py) and only then builds the `UploadPack`.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from music_rights_agent.schemas.report import DISCLAIMER, Check, Verdict
from music_rights_agent.schemas.track import Platform


class PackSource(BaseModel):
    """The finding an item rests on: the check and a verbatim excerpt of that check's report
    text (an obligation, a monetization condition or a policy quote)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    check: Check
    quote: str = Field(min_length=1, max_length=500)


class ChecklistItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=300)
    source: PackSource


class PlatformDraft(BaseModel):
    """What the model writes for one platform."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    platform: Platform
    # Text to paste where the platform asks about AI use; null if the findings ask for none.
    ai_disclosure: str | None = Field(default=None, max_length=1500)
    disclosure_sources: list[PackSource] = Field(default_factory=list, max_length=5)
    checklist: list[ChecklistItem] = Field(default_factory=list, max_length=12)

    @field_validator("ai_disclosure")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return value or None  # whitespace-only is stripped to "" first


class UploadPackDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platforms: list[PlatformDraft] = Field(max_length=len(Platform))


class PlatformPack(PlatformDraft):
    """A verified platform entry: every item and the disclosure have a verified source."""

    verdict: Verdict  # the final verdict of the platform's check (after the human review)


class SkippedPlatform(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Platform
    reason: str


class UploadPack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    generated_at: datetime
    model: str
    platforms: list[PlatformPack] = Field(default_factory=list)
    skipped: list[SkippedPlatform] = Field(default_factory=list)
    # Items (and disclosures) the model wrote that were dropped, because their source could not
    # be verified in the report.
    removed_items: int = Field(default=0, ge=0)
    cost_usd: float | None = None  # as reported by OpenRouter; None = not reported
    markdown: str  # the whole pack as a Markdown file (the download)
    disclaimer: Literal["Not legal advice."] = DISCLAIMER
