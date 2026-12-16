"""Schemas of the Part 2 audio evaluation set (docs/design/audio_check_plan.md, section 3.3).

The set is built by audio_set_build.py from sources with a per-track license and frozen by
audio_set_freeze.py. Two committed files describe it: data/audio_eval/manifest.json (the items)
and data/audio_eval/cases.csv (every evaluation case, one row each). The audio is not committed.

Items of source "synthetic" are made from the other items by evals/audio_set_synthetic.py
(covers re-rendered from a Basic Pitch transcription, cut-up and mixed remixes, tracks with a
Suno part mixed in). They are not real covers, remixes or partly-AI tracks and every report says
so: see docs/design/audio_eval_set.md, section 4.
"""

import hashlib
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Source = Literal["fma", "ccmixter", "suno_cc", "synthetic"]
Partition = Literal["dev", "heldout"]
# reference: in the collection, positives are made from it. distractor: in the collection, only
# there to make it bigger. query: not in the collection (negatives, remixes, AI tracks).
Role = Literal["reference", "distractor", "query"]

# Share of artists in the dev partition (the rest is held-out). The partition is a hash of the
# artist, so adding more tracks later never moves an artist and no artist is in both.
DEV_PERCENT = 33


def _bucket(text: str) -> int:
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big") % 100


def partition_of(artist_id: str, seed: int = 0) -> Partition:
    return "dev" if _bucket(f"{seed}:partition:{artist_id}") < DEV_PERCENT else "heldout"


def role_bucket(artist_id: str, seed: int = 0) -> int:
    """0-99, independent of the partition: decides what an artist's tracks are used for."""
    return _bucket(f"{seed}:role:{artist_id}")


class Audio(BaseModel):
    """Where the bytes are (local, git-ignored) and what they hashed to when the set was built."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["fma_shard", "file"]
    ref: str  # fma_shard: "<shard file>#<row path>"; file: path under data/audio_eval/_cache
    sha256: str = Field(min_length=64, max_length=64)
    bytes: int = Field(gt=0)
    duration_s: float | None = None
    format: str  # MP3, FLAC, ...


class Segment(BaseModel):
    """Where a stretch of a synthetic track comes from: the ground truth for time offsets."""

    model_config = ConfigDict(extra="forbid")

    parent: str  # item id
    query_start_s: float
    parent_start_s: float
    length_s: float  # in the synthetic track
    time_scale: float = 1.0  # synthetic seconds per parent second (1.0: tempo unchanged)


class Synthetic(BaseModel):
    """How a synthetic item was made. Present exactly when the item's source is "synthetic"."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["cover", "remix", "partly_ai"]
    variant: str
    parents: list[str] = Field(min_length=1)
    params: dict[str, str | float | int] = {}
    segments: list[Segment] = []
    tools: str  # library versions that produced the audio (the audio is frozen by its hash)
    marking: str = "SYNTHETIC: made by code from licensed tracks; not a real cover, remix or mix"


class SetItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)  # fma-000123, ccm-71569, suno-1a2b3c4d
    source: Source
    role: Role
    partition: Partition
    title: str = Field(min_length=1)
    artist: str = Field(min_length=1)
    artist_id: str = Field(min_length=1)  # "fma:12", "ccm:user_name", "suno:<creator>"
    album_id: str | None = None
    genre: str | None = None  # FMA top-level genre, or the main ccMixter/Suno genre tag
    license: str = Field(min_length=1)
    license_url: str
    page_url: str
    is_ai: bool = False
    ai_tool: str | None = None
    audio: Audio
    synthetic: Synthetic | None = None
    # Kept for items that must be named in the UI or the docs ("title by artist, license").
    attribution: str

    @model_validator(mode="after")
    def _consistent(self) -> "SetItem":
        if self.is_ai != (self.ai_tool is not None):
            raise ValueError("ai_tool is set exactly when is_ai is true")
        if (self.source == "synthetic") != (self.synthetic is not None):
            raise ValueError("synthetic details are set exactly when the source is synthetic")
        return self

    @property
    def in_collection(self) -> bool:
        return self.role in ("reference", "distractor")


class Relation(BaseModel):
    """A known link between two items, from the source's own data (not from our judgement)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["remix_of", "acappella_of", "sample_of"]
    child: str  # item id of the derived track (a query)
    parent: str  # item id of the source (a reference)
    evidence: str  # URL of the API answer or page that says so


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = 1
    created: date
    seed: int
    sources: dict[str, dict[str, str]]  # per source: dataset/API, revision or date, license note
    items: list[SetItem]
    relations: list[Relation]

    @model_validator(mode="after")
    def _consistent(self) -> "Manifest":
        ids = [i.id for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("item ids must be unique")
        known = set(ids)
        for item in self.items:
            for parent in item.synthetic.parents if item.synthetic else []:
                if parent not in known:
                    raise ValueError(f"{item.id} names an unknown parent {parent}")
        for rel in self.relations:
            if rel.child not in known or rel.parent not in known:
                raise ValueError(f"relation names an unknown item: {rel}")
        # No artist in both partitions (the AI source has a single creator: its tracks are
        # split by track, so it is exempt and says so in `sources`).
        seen: dict[str, str] = {}
        for item in self.items:
            if item.source == "suno_cc":
                continue
            if seen.setdefault(item.artist_id, item.partition) != item.partition:
                raise ValueError(f"artist {item.artist_id} is in both partitions")
        return self

    def by_id(self) -> dict[str, SetItem]:
        return {i.id: i for i in self.items}


# Cases ---------------------------------------------------------------------------------------

# Every transform is a deterministic function of (audio, params, seed); the implementations come
# with the first stage that is evaluated on them (build step 3). Names and parameters are frozen
# here so that the case list is complete before any stage sees it.
EXACT_COPIES: dict[str, dict] = {  # plan class 1: the same file, re-encoded
    "mp3_128": {"codec": "mp3", "kbps": 128},
    "mp3_64": {"codec": "mp3", "kbps": 64},
    "mono_16k": {"channels": 1, "rate": 16000},
}
ALTERED_COPIES: dict[str, dict] = {  # plan class 2: the five of audio_eval.md, then stronger
    "speed_up5": {"speed": 1.05},
    "speed_down5": {"speed": 0.95},
    "eq": {"eq": "low-cut 200 Hz, high boost 4 kHz"},
    "noise20": {"noise_snr_db": 20},
    "excerpt30": {"excerpt_s": 30},
    "pitch_up2": {"semitones": 2, "keep_tempo": True},
    "pitch_down2": {"semitones": -2, "keep_tempo": True},
    "stretch_up10": {"stretch": 1.10, "keep_pitch": True},
    "stretch_down10": {"stretch": 0.90, "keep_pitch": True},
    "reverb": {"reverb": "room, wet 0.3"},
    "lowpass4k": {"lowpass_hz": 4000},  # 8 kHz would do nothing to the 16 kHz pack audio
    "noise10": {"noise_snr_db": 10},
    "speed_up8": {"speed": 1.08},
    "excerpt10": {"excerpt_s": 10},
    "excerpt5": {"excerpt_s": 5},
}
MIXES: dict[str, dict] = {  # plan class 6: the reference under another track
    "mix_m6": {"reference_db": -6},
    "mix_m12": {"reference_db": -12},
}
SPLICE = {"splice10": {"length_s": 10}}  # 10 s of the reference inside another track
# Stage F: the human tracks are what the FMA pack holds (MP3, 16 kHz, mono, 24 kbps) and the
# Suno tracks are 48 kHz stereo MP3 at about 190 kbps, so a detector could tell them apart by
# bandwidth or bitrate alone. `pack_like` brings an AI track to the pack's format; the F bars are
# gated on it. The human tracks get only a heavier codec as a robustness row.
PACK_LIKE: dict = {"channels": 1, "rate": 16000, "codec": "mp3", "kbps": 24}
CODECS_FOR_F_AI: dict[str, dict] = {"mp3_128": EXACT_COPIES["mp3_128"], "pack_like": PACK_LIKE}
CODECS_FOR_F_HUMAN: dict[str, dict] = {"mp3_128": EXACT_COPIES["mp3_128"]}

CaseKind = Literal[
    "exact_copy", "altered_copy", "mixed", "splice",  # positive, made from a reference
    "remix", "acappella",  # positive, known parent (ccMixter)
    # SYNTHETIC (evals/audio_set_synthetic.py): positives with a known parent / partly-AI tracks
    "cover_synth", "remix_synth", "partly_ai_synth",
    "negative", "negative_same_artist",  # nothing in the collection should match
    "f_ai", "f_human", "f_ai_codec", "f_human_codec",  # AI-detector cases (stage F)
]


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    partition: Partition
    kind: CaseKind
    query: str  # item id
    transform: str = ""  # a name of the dicts above, "" for the untouched original
    partner: str = ""  # mixed/splice: the other track
    expected: str  # a reference id, "none" (negatives), "ai" or "human" (stage F)
    stratum: str = ""  # the genre of the query (negatives report per genre)

    def row(self) -> dict[str, str]:
        return self.model_dump()


CASE_FIELDS = list(Case.model_fields)
