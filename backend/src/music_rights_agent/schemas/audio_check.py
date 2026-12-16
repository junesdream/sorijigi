"""The audio check job (POST /runs/{run_id}/audio-jobs): one result per stage, each a hint.

A worker (audio/worker.py: local now, Modal later) answers with `StageResult`s, raw: scores and
time ranges. The backend adds the bands on every read from the limits of this app, as for the
similarity hint (audio/bands.py), so `band` is None only in a worker's raw output. Nothing here
is a verdict: every stage says what it found, with its source, and what it cannot say.
Stage ids follow docs/design/audio_check_plan.md: A AcoustID, B landmark, G style (CLAP).
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.audio import AudioSimilarity, Band, License

StageId = Literal["A", "B", "G"]
# done: the stage ran (it may have found nothing). unavailable: it cannot run here (switched off,
# not installed, no index): not a "no". failed: it broke while running.
StageStatus = Literal["done", "unavailable", "failed"]
JobStatus = Literal["queued", "running", "done", "failed"]

AUDIO_CHECK_NOTE = (
    "Hints to listen to, not evidence of copying and not legal advice. A stage that finds nothing "
    "does not show that a track is original."
)


class ReferenceInfo(BaseModel):
    """A reference recording of our own collection, with its license and a link."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    title: str
    artist: str
    license: License
    url: str


class LandmarkHint(BaseModel):
    """A stretch of the upload that lines up with a stretch of a reference (stage B)."""

    model_config = ConfigDict(extra="forbid")

    reference: ReferenceInfo
    score: int = Field(ge=0)  # aligned hashes: grows with the length of the shared stretch
    band: Band | None = None  # from the score and the upload's length (audio/bands.py)
    query_start_s: float = Field(ge=0)
    query_end_s: float = Field(ge=0)
    reference_start_s: float
    reference_end_s: float
    offset_s: float  # reference time minus upload time

    @model_validator(mode="after")
    def _ordered(self) -> "LandmarkHint":
        if self.query_end_s < self.query_start_s:
            raise ValueError("query_end_s must not be before query_start_s")
        return self


class ReleasedHint(BaseModel):
    """A released recording that AcoustID knows by this fingerprint (stage A)."""

    model_config = ConfigDict(extra="forbid")

    recording_id: str = Field(min_length=1)  # MusicBrainz recording id
    title: str | None = None
    artist: str | None = None
    score: float = Field(ge=0, le=1)
    band: Band | None = None
    url: str  # the MusicBrainz page


class _Stage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: StageStatus
    seconds: float = Field(default=0, ge=0)
    reason: str = ""  # why it is unavailable or failed; never a key or a stack trace
    model_revision: str = ""  # what produced it (library and version, model revision)
    reference_set: str = ""  # what it looked in (collection size, database)

    def _check(self, found: bool) -> None:
        if self.status != "done" and (found or not self.reason):
            raise ValueError("a stage that is not done has a reason and no hints")


class AcoustidStage(_Stage):
    """A: is this a released recording? Non-commercial service (AUDIO_NONCOMMERCIAL)."""

    stage: Literal["A"] = "A"
    recordings: list[ReleasedHint] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "AcoustidStage":
        self._check(bool(self.recordings))
        return self


class LandmarkStage(_Stage):
    """B: does a stretch of the track match a stretch of a reference, and where."""

    stage: Literal["B"] = "B"
    hints: list[LandmarkHint] = Field(default_factory=list)  # best first, one per reference
    query_seconds: float | None = None  # length of the upload that was searched

    @model_validator(mode="after")
    def _consistent(self) -> "LandmarkStage":
        self._check(bool(self.hints))
        return self


class StyleStage(_Stage):
    """G: which licensed reference songs sound similar (CLAP)."""

    stage: Literal["G"] = "G"
    similarity: AudioSimilarity | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "StyleStage":
        self._check(self.similarity is not None)
        if self.status == "done" and self.similarity is None:
            raise ValueError("a finished style stage has its similarity")
        return self


StageResult = Annotated[AcoustidStage | LandmarkStage | StyleStage, Field(discriminator="stage")]


class AudioJob(BaseModel):
    """An audio check: where it is, and the stage results that exist so far (in finishing order).

    `expected_stages` are the stages this server runs, so a page can show the ones still to come.
    """

    model_config = ConfigDict(extra="forbid")

    job_id: str
    run_id: str
    status: JobStatus
    created_at: datetime
    finished_at: datetime | None = None
    expected_stages: list[StageId]
    stages: list[StageResult] = Field(default_factory=list)
    error: str = ""  # set when the job itself failed (not a stage)
    note: Literal[
        "Hints to listen to, not evidence of copying and not legal advice. A stage that finds "
        "nothing does not show that a track is original."
    ] = AUDIO_CHECK_NOTE

    @model_validator(mode="after")
    def _consistent(self) -> "AudioJob":
        ids = [s.stage for s in self.stages]
        if len(ids) != len(set(ids)):
            raise ValueError("a stage appears once")
        if not set(ids) <= set(self.expected_stages):
            raise ValueError("a stage result is not an expected stage")
        if self.status == "failed" and not self.error:
            raise ValueError("a failed job says why")
        return self
