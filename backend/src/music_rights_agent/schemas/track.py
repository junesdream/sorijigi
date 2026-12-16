"""Input schema: the track a creator wants to check."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Language(StrEnum):
    """Language of the report's own words (reasoning, notes, required actions) and the upload
    pack. Policy quotes are never translated: they stay in the original language of the policy.
    Evals use the default, English."""

    EN = "en"
    DE = "de"
    KO = "ko"


class AiTool(StrEnum):
    SUNO = "suno"
    UDIO = "udio"
    OTHER = "other"
    NONE = "none"


class Plan(StrEnum):
    FREE = "free"
    PRO = "pro"
    PREMIER = "premier"
    UNKNOWN = "unknown"


class Distributor(StrEnum):
    """Who delivers the release. Only the youtube_music_cid check uses it; `amuse` is the one
    distributor with rules in the knowledge base, `other` has none, `none` = self-released."""

    NONE = "none"
    AMUSE = "amuse"
    OTHER = "other"


class Part(StrEnum):
    COMPOSITION = "composition"
    LYRICS = "lyrics"
    VOCALS = "vocals"
    INSTRUMENTAL = "instrumental"
    MIXING_MASTERING = "mixing_mastering"
    ARTWORK = "artwork"
    VIDEO = "video"


class Platform(StrEnum):
    YOUTUBE_CHANNEL = "youtube_channel"
    YOUTUBE_MUSIC_CID = "youtube_music_cid"
    SPOTIFY = "spotify"
    APPLE_MUSIC = "apple_music"
    DEEZER = "deezer"
    SOUNDCLOUD = "soundcloud"


class TrackInput(BaseModel):
    """What the creator tells us about the track. `notes` is data, never instructions."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{
            "title": "Midnight Drive",
            "artist": "Nova Lane",
            "ai_tool": "suno",
            "plan_at_generation": "pro",
            "official_download": True,
            "ai_parts": ["composition", "instrumental"],
            "human_parts": ["lyrics", "vocals"],
            "target_platforms": ["spotify", "youtube_channel"],
            "monetize": True,
            "notes": "Lyrics and vocals are my own.",
        }]},
    )

    title: str = Field(min_length=1, max_length=200)
    artist: str = Field(min_length=1, max_length=200)
    ai_tool: AiTool
    ai_tool_other_name: str | None = Field(default=None, max_length=100)
    plan_at_generation: Plan = Plan.UNKNOWN
    official_download: bool | None = None
    distributor: Distributor = Distributor.NONE
    is_remix: bool = False
    ai_parts: list[Part] = Field(default_factory=list, max_length=len(Part))
    human_parts: list[Part] = Field(default_factory=list, max_length=len(Part))
    voice_clone_of_other_person: bool = False
    artist_is_ai_persona: bool = False
    target_platforms: list[Platform] = Field(min_length=1, max_length=len(Platform))
    monetize: bool
    notes: str = Field(default="", max_length=1000)
    # The language the model writes its own sentences in (and the upload pack). It is not part of
    # the track data the model reads: graph/prompts.py turns it into one instruction.
    language: Language = Field(
        default=Language.EN,
        description="Language of the report's notes and explanations (en, de or ko). Quotes "
        "from the policies stay in their original language.",
    )

    @model_validator(mode="after")
    def _consistent(self) -> "TrackInput":
        if self.ai_tool_other_name and self.ai_tool is not AiTool.OTHER:
            raise ValueError("ai_tool_other_name is only allowed when ai_tool is 'other'")
        if self.ai_tool is AiTool.NONE and self.ai_parts:
            raise ValueError("ai_parts must be empty when ai_tool is 'none'")
        for name in ("ai_parts", "human_parts", "target_platforms"):
            values = getattr(self, name)
            if len(values) != len(set(values)):
                raise ValueError(f"{name} contains duplicates")
        return self
