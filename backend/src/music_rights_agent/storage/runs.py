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
        "status TEXT NOT NULL, created_at TEXT NOT NULL, total_cost_usd REAL)"
    )
    async with db.execute("PRAGMA table_info(runs)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    if "total_cost_usd" not in columns:  # table from an older version
        await db.execute("ALTER TABLE runs ADD COLUMN total_cost_usd REAL")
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


async def finish_run(
    db: aiosqlite.Connection, run_id: str, status: RunStatus, total_cost_usd: float
) -> None:
    """Status and the cost so far, written whenever a stream ends (paused, done, error, cut)."""
    await db.execute(
        "UPDATE runs SET status = ?, total_cost_usd = ? WHERE run_id = ?",
        (status.value, total_cost_usd, run_id),
    )
    await db.commit()


async def todays_cost(db: aiosqlite.Connection) -> float:
    """Cost of the runs created today (UTC). Runs that have not ended yet count as 0."""
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    async with db.execute(
        "SELECT COALESCE(SUM(total_cost_usd), 0) FROM runs WHERE created_at >= ?",
        (midnight.isoformat(),),
    ) as cursor:
        row = await cursor.fetchone()
    return float(row[0])
