"""Reference songs for the audio similarity hint: manifest entries and search matches."""

from datetime import date
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Licenses a reference song may have: commercial use allowed, no NonCommercial/NoDerivatives
# terms, simple to attribute. Names are those of the FMA pack on Hugging Face.
License = Literal[
    "CC0 1.0",
    "Public Domain Mark 1.0",
    "CC-BY 1.0",
    "CC-BY 2.0",
    "CC-BY 2.5",
    "CC-BY 3.0",
    "CC-BY 4.0",
]
ALLOWED_LICENSES: tuple[str, ...] = get_args(License)


class AudioRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    fma_id: int = Field(ge=0)
    title: str = Field(min_length=1)
    artist: str = Field(min_length=1)
    license: License
    url: str = Field(min_length=1)  # the track's page on freemusicarchive.org
    verified: bool  # the license was checked (how: license_check; when: verified_at)
    verified_at: date | None = None
    # page: the track's FMA page was reachable and names the track (full mode's 28 references).
    # fma_metadata: the pack's license label agreed with FMA's own metadata for the track (the
    # eval set build; stage G's references, scripts/style_refs.py).
    license_check: Literal["page", "fma_metadata"] = "page"
    # reference: searched for matches. heldout: never in the collection, used as evaluation
    # negatives (songs that must not match).
    role: Literal["reference", "heldout"]

    @field_validator("url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("url must be http(s)")
        return value


class AudioRefManifest(BaseModel):
    """manifest.json: the tracks in the same order as the rows of embeddings.npy."""

    model_config = ConfigDict(extra="forbid")

    model_id: str
    model_revision: str  # embeddings are only comparable within one model revision
    dataset: dict[str, str]  # where the audio came from (repo, revision, shard)
    created: date
    tracks: list[AudioRef]

    @model_validator(mode="after")
    def _unique_ids(self) -> "AudioRefManifest":
        ids = [t.id for t in self.tracks]
        if len(ids) != len(set(ids)):
            raise ValueError("track ids must be unique")
        return self

    def of_role(self, role: str) -> list[AudioRef]:
        return [t for t in self.tracks if t.role == role]


class AudioMatch(BaseModel):
    """One similar reference song: the score is a hint, never a verdict."""

    id: str
    title: str
    artist: str
    license: License
    url: str
    verified: bool
    score: float  # centered cosine similarity, -1..1


AUDIO_NOTE = (
    "Sounds similar to the listed licensed references \u2013 a style hint, not evidence of "
    "copying. Not legal advice."
)


class ValidatedAudio(BaseModel):
    """What the upload validation found out about the file (from its header, not its name)."""

    format: Literal["WAV", "FLAC", "MP3"]
    duration_s: float
    sample_rate: int
    channels: int
    size_bytes: int


AUDIO_LIGHT_NOTE = "Similarity check needs full mode."


class AudioTags(BaseModel):
    """Title, artist and album from the file's own tags. Text written by whoever made the
    file: shown to people, never given to the model."""

    title: str | None = None
    artist: str | None = None
    album: str | None = None


class AudioFileInfo(ValidatedAudio):
    """AUDIO_MODE=light: what mutagen read from the uploaded file. No similarity, no verdict."""

    bitrate_kbps: int | None = None  # None when the file does not say
    tags: AudioTags = Field(default_factory=AudioTags)
    note: Literal["Similarity check needs full mode."] = AUDIO_LIGHT_NOTE


Band = Literal["high", "medium", "low"]  # how close the score is to the altered-copy range


class SimilarityHit(BaseModel):
    """One licensed reference that sounds similar. A hint with its license, never a verdict."""

    model_config = ConfigDict(extra="forbid")

    title: str
    artist: str
    license: License
    url: str
    score: float  # centered cosine similarity, rounded to 2 decimals
    # From the score and the limits of its set (audio/bands.py), never stored. None: the set has
    # no measured bands (stage G's 496 references, docs/evaluation/audio_style.md).
    band: Band | None

    @field_validator("score")
    @classmethod
    def _round(cls, value: float) -> float:
        return round(value, 2)


class LandmarkMatch(BaseModel):
    """A reference whose landmarks line up in time with a stretch of the upload (stage B).

    `score` counts the hashes that agree on one time offset; it grows with the length of the
    shared stretch, so it is read together with `query_hashes`. A hint to listen, never a verdict.
    """

    model_config = ConfigDict(extra="forbid")

    reference_id: str = Field(min_length=1)
    score: int = Field(ge=0)
    query_hashes: int = Field(ge=0)  # hashes of the upload that were looked up
    offset_s: float  # reference time minus upload time
    query_start_s: float = Field(ge=0)
    query_end_s: float = Field(ge=0)
    reference_start_s: float
    reference_end_s: float

    @model_validator(mode="after")
    def _ordered(self) -> "LandmarkMatch":
        if self.query_end_s < self.query_start_s:
            raise ValueError("query_end_s must not be before query_start_s")
        return self


class ReleasedRecording(BaseModel):
    """A recording of the AcoustID database whose fingerprint agrees with the upload (stage A)."""

    model_config = ConfigDict(extra="forbid")

    recording_id: str = Field(min_length=1)  # MusicBrainz recording id
    title: str | None = None
    artist: str | None = None
    score: float = Field(ge=0, le=1)  # the service's fingerprint similarity, 0-1

    @property
    def url(self) -> str:
        return f"https://musicbrainz.org/recording/{self.recording_id}"


class AcoustidResult(BaseModel):
    """Answer of stage A: is the upload (its first 120 s) a recording AcoustID knows?

    `no_match` only means the database holds no such fingerprint: it says nothing about whether
    the track is original. `unavailable` is a failed lookup (no `fpcalc`, network, rate limit),
    never a "no". Non-commercial service: `AUDIO_NONCOMMERCIAL` must be on.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["match", "no_match", "unavailable"]
    recordings: list[ReleasedRecording] = Field(default_factory=list)  # best first, >= min score
    duration_s: float | None = None  # of the whole file, as fpcalc reports it
    reason: str = ""  # why it is unavailable (never contains the API key)

    @model_validator(mode="after")
    def _consistent(self) -> "AcoustidResult":
        if (self.status == "match") != bool(self.recordings):
            raise ValueError("recordings are set exactly when the status is match")
        if self.status == "unavailable" and not self.reason:
            raise ValueError("unavailable needs a reason")
        scores = [r.score for r in self.recordings]
        if scores != sorted(scores, reverse=True):
            raise ValueError("recordings must be sorted by score, best first")
        return self


class AudioSimilarity(BaseModel):
    """Result for an uploaded track: the most similar references, best first.

    Each hit has a band (high / medium / low) and `top_band` is the band of the best hit. The
    bands come from the settings (docs/evaluation/audio_eval.md): a hint, never a verdict.
    """

    model_config = ConfigDict(extra="forbid")

    hits: list[SimilarityHit]
    model: str
    reference_count: int  # references searched (only those with a verified license)
    top_band: Band | None  # band of hits[0]; None without hits or for a set without bands
    # Which set was searched, and so which band limits apply: audio_refs (full mode, 28 songs,
    # the settings) or audio_style (stage G, the landmark index's tracks, audio/constants.py).
    collection: Literal["audio_refs", "audio_style"] = "audio_refs"
    note: Literal[
        "Sounds similar to the listed licensed references \u2013 a style hint, not evidence of "
        "copying. Not legal advice."
    ] = AUDIO_NOTE

    @model_validator(mode="after")
    def _consistent(self) -> "AudioSimilarity":
        scores = [hit.score for hit in self.hits]
        if scores != sorted(scores, reverse=True):
            raise ValueError("hits must be sorted by score, best first")
        if self.top_band != (self.hits[0].band if self.hits else None):
            raise ValueError("top_band must be the band of the best hit")
        return self
