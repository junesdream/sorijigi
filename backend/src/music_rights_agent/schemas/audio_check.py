"""The audio check job (POST /runs/{run_id}/audio-jobs): one result per stage, each a hint.

A worker (audio/worker.py: local now, Modal later) answers with `StageResult`s, raw: scores and
time ranges. The backend adds the bands on every read from the limits of this app, as for the
similarity hint (audio/bands.py), so `band` is None only in a worker's raw output. Nothing here
is a verdict: every stage says what it found, with its source, and what it cannot say.
Stage ids follow docs/design/audio_check_plan.md: A AcoustID, A2 a commercial recognition
service, B landmark, C Demucs stems (B and
G on the vocals and on the instrumental), D harmony (E, the melody, is evidence inside D), F SONICS
detector, G style (CLAP).
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.audio import AudioSimilarity, Band, License

StageId = Literal["A", "A2", "B", "C", "D", "F", "G"]
# done: the stage ran (it may have found nothing). unavailable: it cannot run here (switched off,
# not installed, no index): not a "no". failed: it broke while running.
StageStatus = Literal["done", "unavailable", "failed"]
JobStatus = Literal["queued", "running", "done", "failed"]
# Stages whose result only the owner of the run may see (decision 4 of the plan): F.
OWNER_ONLY_STAGES: frozenset[str] = frozenset({"F"})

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


class RecognizedHint(BaseModel):
    """A released recording that a recognition service names for one excerpt (stage A2).

    No score and no band: the service returns none, and how often it is wrong was not measured.
    """

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    artist: str = Field(min_length=1)
    album: str | None = None
    release_date: str | None = None
    label: str | None = None
    url: str | None = None  # the service's link to the song
    timecode: str | None = None  # where in the recording the excerpt is, as the service writes it
    excerpt_start_s: float = Field(ge=0)  # the excerpt of the upload that was recognised
    excerpt_end_s: float = Field(ge=0)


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


class RecognitionStage(_Stage):
    """A2: does a commercial recognition service know the upload? Sends audio excerpts to it."""

    stage: Literal["A2"] = "A2"
    recordings: list[RecognizedHint] = Field(default_factory=list)
    excerpts: int = Field(default=0, ge=0)  # how many excerpts were sent (one paid request each)

    @model_validator(mode="after")
    def _consistent(self) -> "RecognitionStage":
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


StemName = Literal["vocals", "instrumental"]


class StemHints(BaseModel):
    """What B and G find in one stem: the same hints as for the full mix, for that stem only."""

    model_config = ConfigDict(extra="forbid")

    stem: StemName
    landmark: list[LandmarkHint] = Field(default_factory=list)  # best first
    style: AudioSimilarity | None = None


class StemsStage(_Stage):
    """C: Demucs splits the track into vocals and instrumental, and B and G search each stem.

    No verdict of its own: a preprocessing stage whose hints say "this reference is in the
    instrumental" or "in the vocals", e.g. a reference under another track.
    Non-commercial class (AUDIO_NONCOMMERCIAL).
    """

    stage: Literal["C"] = "C"
    stems: list[StemHints] = Field(default_factory=list)
    query_seconds: float | None = None  # length of the stems that were searched

    @model_validator(mode="after")
    def _consistent(self) -> "StemsStage":
        self._check(bool(self.stems))
        if self.status == "done" and sorted(s.stem for s in self.stems) != [
            "instrumental", "vocals",
        ]:
            raise ValueError("a finished stems stage has both stems, once each")
        return self


class CoverHint(BaseModel):
    """A reference whose harmony (and, where it ran, melody) a stretch of the upload follows."""

    model_config = ConfigDict(extra="forbid")

    reference: ReferenceInfo
    score: float  # what the band is judged on: D's z, or D+E's where the melody ran
    band: Band | None = None  # from the score and the limits of audio/constants.py
    harmony: float  # D: standard deviations above the other references' median
    melody: float | None = None  # E: the same for the melody line; None where E did not run


class CoverStage(_Stage):
    """D: does the harmony (and melody) of the track follow that of a reference, as in a cover?

    "May be a cover of it or built on it", never "copy": chords are shared by many songs, and the
    search was measured only on computer-made covers (docs/evaluation/audio_cover.md).
    Non-commercial class (Essentia is AGPL; AUDIO_NONCOMMERCIAL and AUDIO_COVER).
    """

    stage: Literal["D"] = "D"
    hints: list[CoverHint] = Field(default_factory=list)  # best first
    query_seconds: float | None = None  # length of the upload that was searched
    melody_used: bool = False  # E ran and is part of the scores

    @model_validator(mode="after")
    def _consistent(self) -> "CoverStage":
        self._check(bool(self.hints))
        return self


class DetectorRates(BaseModel):
    """What the detector got wrong on the frozen evaluation (docs/evaluation/audio_detector.md).

    Shown in the same sentence as its answer. The numbers are measured on tracks of one format
    (16 kHz mono MP3 24 kbps, human; Suno re-encoded the same way) and say nothing about other
    generators or about audio that was edited, mixed or made with other tools.
    """

    model_config = ConfigDict(extra="forbid")

    evaluation: str  # where the numbers come from
    human_tracks: int = Field(gt=0)
    human_flagged: int = Field(ge=0)
    false_positive_rate: float = Field(ge=0, le=1)  # human tracks the detector flags
    false_positive_upper95: float = Field(ge=0, le=1)  # one-sided Clopper-Pearson
    ai_tracks: int = Field(gt=0)
    ai_detected: int = Field(ge=0)
    detection_rate: float = Field(ge=0, le=1)  # Suno tracks the detector flags (same format)
    detection_lower95: float = Field(ge=0, le=1)  # lower end of the two-sided 95 % interval


class DetectorStage(_Stage):
    """F: does the detector flag typical Suno or Udio artefacts? Owner only, with its error rates.

    Never "AI-generated: yes or no": a flag is a score at or above the threshold on the one
    stretch the model saw. `owner_only` marks what only the person who owns the run may be shown
    (decision 4 of the plan); it is enforced where login exists (audio/check_bands.py).
    """

    stage: Literal["F"] = "F"
    score: float | None = Field(default=None, ge=0, le=1)  # probability of "synthetic", the crop
    flagged: bool | None = None  # score >= threshold
    threshold: float | None = Field(default=None, ge=0, le=1)
    window_start_s: float | None = Field(default=None, ge=0)  # the stretch the model saw
    window_end_s: float | None = Field(default=None, ge=0)
    track_seconds: float | None = Field(default=None, ge=0)
    rates: DetectorRates | None = None
    owner_only: bool = True

    @model_validator(mode="after")
    def _consistent(self) -> "DetectorStage":
        self._check(self.score is not None)
        if self.status == "done" and (
            self.score is None or self.flagged is None or self.threshold is None
            or self.rates is None or self.window_start_s is None or self.window_end_s is None
        ):
            raise ValueError("a finished detector stage has score, flag, threshold, window, rates")
        return self


StageResult = Annotated[
    AcoustidStage | RecognitionStage | LandmarkStage | StemsStage | CoverStage | DetectorStage
    | StyleStage,
    Field(discriminator="stage"),
]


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
