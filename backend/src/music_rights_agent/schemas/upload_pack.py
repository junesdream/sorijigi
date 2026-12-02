"""Upload pack: per platform an AI-disclosure text and an upload checklist, from the final report.

The model writes an `UploadPackDraft` that cites entries of the report by id only; code checks
that each id belongs to the platform's check or the AI tool license check (upload_pack/verify.py)
and builds the `UploadPack` with the exact text of the cited entries.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from music_rights_agent.schemas.report import DISCLAIMER, Check, Verdict
from music_rights_agent.schemas.track import Platform

EntryKind = Literal["obligation", "monetization_condition", "evidence"]


class PackEntry(BaseModel):
    """One entry of the report (an obligation, a monetization condition or a policy quote) with
    its id. The text is copied from the report by code, never written by the model."""

    model_config = ConfigDict(extra="forbid")

    id: str
    check: Check
    kind: EntryKind
    text: str


class PlatformDraft(BaseModel):
    """What the model writes for one platform: a disclosure text and the ids it cites."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    platform: Platform
    # Text to paste where the platform asks about AI use; required for every platform.
    ai_disclosure: str = Field(min_length=1, max_length=1500)
    # Report entries the disclosure rests on (ids, e.g. "spotify.o1").
    disclosure_entry_ids: list[str] = Field(default_factory=list, max_length=8)
    # Obligations and monetization conditions to do when uploading, in the order to do them.
    checklist_entry_ids: list[str] = Field(default_factory=list, max_length=20)


class UploadPackDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platforms: list[PlatformDraft] = Field(max_length=len(Platform))


class PlatformPack(BaseModel):
    """A verified platform entry: the checklist and the sources are exact entries of the report."""

    model_config = ConfigDict(extra="forbid")

    platform: Platform
    verdict: Verdict  # the final verdict of the platform's check (after the human review)
    ai_disclosure: str
    disclosure_sources: list[PackEntry] = Field(default_factory=list)
    checklist: list[PackEntry] = Field(default_factory=list)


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
    # Cited ids that were dropped: not an entry of the report, of another platform's check, or
    # not usable for that list (a policy quote is no checklist step).
    removed_items: int = Field(default=0, ge=0)
    cost_usd: float | None = None  # as reported by OpenRouter; None = not reported
    markdown: str  # the whole pack as a Markdown file (the download)
    disclaimer: Literal["Not legal advice."] = DISCLAIMER
