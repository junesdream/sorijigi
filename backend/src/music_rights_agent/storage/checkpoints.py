"""SQLite checkpointer for graph runs."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from music_rights_agent.config import get_settings
from music_rights_agent.schemas.report import (
    CheckResult,
    Citation,
    Evidence,
    Finding,
    Report,
    ReportStatus,
    Verdict,
)
from music_rights_agent.schemas.review import ReviewAction, ReviewDecision, VerdictOverride
from music_rights_agent.schemas.track import (
    AiTool,
    Distributor,
    Language,
    Part,
    Plan,
    Platform,
    TrackInput,
)
from music_rights_agent.schemas.usage import NodeUsage

# Our own state types, allowed explicitly so checkpoint loading needs no permissive mode.
STATE_TYPES = [
    TrackInput, AiTool, Plan, Distributor, Part, Platform, Language,
    Finding, Citation, Verdict,
    Report, CheckResult, Evidence, ReportStatus,
    ReviewDecision, ReviewAction, VerdictOverride,
    NodeUsage,
]


def make_serde() -> JsonPlusSerializer:
    """Checkpoint serializer that only loads the types above (plus LangGraph's safe types)."""
    return JsonPlusSerializer(allowed_msgpack_modules=STATE_TYPES)


@asynccontextmanager
async def open_checkpointer(db_path: Path | None = None) -> AsyncIterator[AsyncSqliteSaver]:
    """SQLite checkpointer; one connection per call (a new call = a new connection)."""
    db_path = db_path or get_settings().checkpoint_db
    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(db_path)) as conn:
        # Wait instead of failing if another process (e.g. the CLI) holds a write lock.
        await conn.execute("PRAGMA busy_timeout = 5000")
        yield AsyncSqliteSaver(conn, serde=make_serde())
