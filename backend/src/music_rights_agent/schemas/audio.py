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
    verified: bool  # the page was reachable and names the track (see verified_at)
    verified_at: date | None = None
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
