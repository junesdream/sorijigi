"""Bands of the audio check: how far a score is above what unrelated tracks reach.

Computed whenever a job is returned or read, from the limits in audio/constants.py (landmark,
AcoustID) and the settings (style, as before), never trusted from storage or from the worker.
Nothing here imports the audio extra.
"""

from music_rights_agent.audio.bands import with_bands
from music_rights_agent.audio.constants import (
    ACOUSTID_HIGH,
    ACOUSTID_MIN_SCORE,
    COVER_HIGH_MARGIN,
    COVER_LIMITS,
    LANDMARK_LIMITS,
)
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import Band
from music_rights_agent.schemas.audio_check import (
    OWNER_ONLY_STAGES,
    AcoustidStage,
    AudioJob,
    CoverStage,
    LandmarkStage,
    StageResult,
    StemsStage,
    StyleStage,
)


def landmark_limit(query_seconds: float) -> int:
    """The score that 1 % of unrelated tracks reach, for a query of this length."""
    return next(limit for shorter_than, limit in LANDMARK_LIMITS if query_seconds < shorter_than)


def landmark_band(score: int, query_seconds: float) -> Band:
    """low: below the limit (chance is likely); high: twice the limit; medium: in between."""
    limit = landmark_limit(query_seconds)
    if score >= 2 * limit:
        return "high"
    return "medium" if score >= limit else "low"


def acoustid_band(score: float) -> Band:
    if score >= ACOUSTID_HIGH:
        return "high"
    return "medium" if score >= ACOUSTID_MIN_SCORE else "low"


def cover_band(score: float, melody_used: bool) -> Band:
    """low: not above what unrelated tracks reach (1 % of the negatives did); high: well above."""
    limit = COVER_LIMITS["D+E" if melody_used else "D"]
    if score > limit + COVER_HIGH_MARGIN:
        return "high"
    return "medium" if score > limit else "low"


def banded_stage(stage: StageResult, settings: Settings) -> StageResult:
    """The stage with its bands (re)computed."""
    if isinstance(stage, LandmarkStage):
        seconds = stage.query_seconds or 0.0
        hints = [h.model_copy(update={"band": landmark_band(h.score, seconds)})
                 for h in stage.hints]
        return stage.model_copy(update={"hints": hints})
    if isinstance(stage, StemsStage):  # the bands of B and G, per stem (a stem is shorter audio)
        seconds = stage.query_seconds or 0.0
        return stage.model_copy(update={"stems": [
            s.model_copy(update={
                "landmark": [h.model_copy(update={"band": landmark_band(h.score, seconds)})
                             for h in s.landmark],
                "style": with_bands(s.style, settings) if s.style else None})
            for s in stage.stems]})
    if isinstance(stage, CoverStage):
        hints = [h.model_copy(update={"band": cover_band(h.score, stage.melody_used)})
                 for h in stage.hints]
        return stage.model_copy(update={"hints": hints})
    if isinstance(stage, AcoustidStage):
        found = [r.model_copy(update={"band": acoustid_band(r.score)}) for r in stage.recordings]
        return stage.model_copy(update={"recordings": found})
    if isinstance(stage, StyleStage) and stage.similarity is not None:
        return stage.model_copy(update={"similarity": with_bands(stage.similarity, settings)})
    return stage


def banded_job(job: AudioJob, settings: Settings, *, owner: bool = True) -> AudioJob:
    """The job as it is shown: bands computed, and without the stages only the owner may see.

    Both job routes and the run view are owner-scoped (`api/owner.py`: somebody else's run, and so
    its jobs, answers 404), so the only caller that ever gets a job is the owner and passes the
    default. A route that would show a job to anyone else (a reviewer, a shared page) must pass
    `owner=False`; the owner-only stages are then gone from what they get.
    """
    stages = [banded_stage(s, settings) for s in job.stages]
    if owner:
        return job.model_copy(update={"stages": stages})
    return job.model_copy(update={
        "stages": [s for s in stages if s.stage not in OWNER_ONLY_STAGES],
        "expected_stages": [s for s in job.expected_stages if s not in OWNER_ONLY_STAGES],
    })
