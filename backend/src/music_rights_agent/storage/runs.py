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
        "status TEXT NOT NULL, created_at TEXT NOT NULL, total_cost_usd REAL, audio_json TEXT, "
        "catalog_id TEXT)"
    )
    async with db.execute("PRAGMA table_info(runs)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    new_columns = (("total_cost_usd", "REAL"), ("audio_json", "TEXT"), ("catalog_id", "TEXT"))
    for column, kind in new_columns:
        if column not in columns:  # table from an older version
            await db.execute(f"ALTER TABLE runs ADD COLUMN {column} {kind}")
    await db.commit()


async def create_run(
    db: aiosqlite.Connection,
    run_id: str,
    input_json: str,
    status: RunStatus = RunStatus.CREATED,
    catalog_id: str | None = None,
    commit: bool = True,
) -> None:
    """Insert a run. `commit=False` leaves the transaction open (a catalog creates all its
    runs, and the catalog row, in one transaction: storage/catalogs.py)."""
    await db.execute(
        "INSERT INTO runs (run_id, input_json, status, created_at, catalog_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (run_id, input_json, status.value, datetime.now(UTC).isoformat(), catalog_id),
    )
    if commit:
        await db.commit()


async def get_run(db: aiosqlite.Connection, run_id: str) -> dict | None:
    async with db.execute(
        "SELECT run_id, input_json, status, created_at, audio_json, catalog_id "
        "FROM runs WHERE run_id = ?",
        (run_id,),
    ) as cursor:
        row = await cursor.fetchone()
    if row is None:
        return None
    keys = ("run_id", "input_json", "status", "created_at", "audio_json", "catalog_id")
    return dict(zip(keys, row, strict=True))


async def done_run_ids(db: aiosqlite.Connection) -> list[str]:
    """Ids of the finished runs, oldest first."""
    async with db.execute(
        "SELECT run_id FROM runs WHERE status = ? ORDER BY created_at", (RunStatus.DONE.value,)
    ) as cursor:
        return [row[0] for row in await cursor.fetchall()]


async def set_status(db: aiosqlite.Connection, run_id: str, status: RunStatus) -> None:
    await db.execute("UPDATE runs SET status = ? WHERE run_id = ?", (status.value, run_id))
    await db.commit()


async def set_audio(db: aiosqlite.Connection, run_id: str, audio_json: str) -> bool:
    """Store the similarity result of the run's audio; False if it already has one.

    Only the result is stored, never the audio itself."""
    cursor = await db.execute(
        "UPDATE runs SET audio_json = ? WHERE run_id = ? AND audio_json IS NULL",
        (audio_json, run_id),
    )
    await db.commit()
    return cursor.rowcount == 1


async def finish_run(
    db: aiosqlite.Connection, run_id: str, status: RunStatus, total_cost_usd: float
) -> None:
    """Status and the cost so far, written whenever a stream ends (paused, done, error, cut)."""
    await db.execute(
        "UPDATE runs SET status = ?, total_cost_usd = ? WHERE run_id = ?",
        (status.value, total_cost_usd, run_id),
    )
    await db.commit()


async def add_cost(db: aiosqlite.Connection, run_id: str, cost_usd: float) -> None:
    """Add a cost that came after the run's stream ended (the upload pack), so the daily and
    the catalog budget count it."""
    await db.execute(
        "UPDATE runs SET total_cost_usd = COALESCE(total_cost_usd, 0) + ? WHERE run_id = ?",
        (cost_usd, run_id),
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
