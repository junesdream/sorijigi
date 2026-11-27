"""The `runs` table: one row per API run, in the same SQLite file as the checkpoints.

run_id is also the LangGraph thread_id. Functions take the open aiosqlite connection.
"""

from datetime import UTC, datetime

import aiosqlite

from music_rights_agent.schemas.run import RunStatus


async def init_runs_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS runs ("
        "run_id TEXT PRIMARY KEY, input_json TEXT NOT NULL, "
        "status TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    await db.commit()


async def create_run(
    db: aiosqlite.Connection, run_id: str, input_json: str, status: RunStatus = RunStatus.CREATED
) -> None:
    await db.execute(
        "INSERT INTO runs (run_id, input_json, status, created_at) VALUES (?, ?, ?, ?)",
        (run_id, input_json, status.value, datetime.now(UTC).isoformat()),
    )
    await db.commit()


async def get_run(db: aiosqlite.Connection, run_id: str) -> dict | None:
    async with db.execute(
        "SELECT run_id, input_json, status, created_at FROM runs WHERE run_id = ?", (run_id,)
    ) as cursor:
        row = await cursor.fetchone()
    if row is None:
        return None
    return dict(zip(("run_id", "input_json", "status", "created_at"), row, strict=True))


async def set_status(db: aiosqlite.Connection, run_id: str, status: RunStatus) -> None:
    await db.execute("UPDATE runs SET status = ? WHERE run_id = ?", (status.value, run_id))
    await db.commit()
