"""API models for catalog mode: a CSV of tracks, one run per track, one shared budget."""

from datetime import datetime

from pydantic import BaseModel, Field

from music_rights_agent.schemas.run import FindingSummary, RunStatus
from music_rights_agent.schemas.track import AiTool, Platform

MAX_CATALOG_TRACKS = 20  # rows of one CSV
CATALOG_MAX_BYTES = 128 * 1024  # size of the CSV (20 rows of maximal length are about 30 KB)


class CatalogRowError(BaseModel):
    """What is wrong in one row. `row` counts the tracks below the header from 1 (blank lines
    are skipped), 0 for a problem of the whole file (header, size, row count). No input value
    is echoed back."""

    row: int
    field: str | None = None
    message: str


class CatalogRejected(BaseModel):
    """The 422 body of POST /catalogs: nothing was created."""

    detail: str
    errors: list[CatalogRowError] = Field(default_factory=list)


class CatalogRunRef(BaseModel):
    """One track of a catalog: its CSV row and the run that belongs to it."""

    row: int
    run_id: str
    title: str
    artist: str
    target_platforms: list[Platform]  # the platform checks the track will get (plus the license)
    status: RunStatus


class CatalogCreated(BaseModel):
    catalog_id: str
    budget_usd: float  # total for all runs of the catalog (CATALOG_BUDGET_USD)
    runs: list[CatalogRunRef]


class CatalogTrack(CatalogRunRef):
    """A track with its progress. `verdicts` come from the report once there is one (including
    the reviewer's changes), otherwise from the checks finished so far. `ai_tool` tells the UI
    whether a license check applies at all (none for `none`); null only if it is unknown."""

    ai_tool: AiTool | None = None
    verdicts: list[FindingSummary] = Field(default_factory=list)
    total_cost_usd: float = 0.0
    cost_complete: bool = True


class CatalogView(BaseModel):
    catalog_id: str
    created_at: datetime
    budget_usd: float
    total_cost_usd: float = 0.0  # sum over the tracks (a lower bound unless cost_complete)
    cost_complete: bool = True
    tracks: list[CatalogTrack]
