"""The `upload_packs` table: the generated upload pack of a run (the cache), one row per run.

Same SQLite file as the runs. A run is final once it is done, so a stored pack never goes stale.
Functions take the open aiosqlite connection.
"""

from datetime import UTC, datetime

import aiosqlite


async def init_upload_packs_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS upload_packs ("
        "run_id TEXT PRIMARY KEY, pack_json TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    await db.commit()


async def get_pack_json(db: aiosqlite.Connection, run_id: str) -> str | None:
    async with db.execute(
        "SELECT pack_json FROM upload_packs WHERE run_id = ?", (run_id,)
    ) as cursor:
        row = await cursor.fetchone()
    return None if row is None else row[0]


async def save_pack_json(db: aiosqlite.Connection, run_id: str, pack_json: str) -> None:
    """Store the pack; a pack that cannot be read any more (older schema) is replaced."""
    await db.execute(
        "INSERT OR REPLACE INTO upload_packs (run_id, pack_json, created_at) VALUES (?, ?, ?)",
        (run_id, pack_json, datetime.now(UTC).isoformat()),
    )
    await db.commit()


async def pack_cost(db: aiosqlite.Connection, run_id: str) -> float:
    """Cost of the run's stored pack (0 without a pack or without a reported cost).

    Read with SQLite's json_extract, so a pack of an older schema still counts."""
    async with db.execute(
        "SELECT COALESCE(json_extract(pack_json, '$.cost_usd'), 0) FROM upload_packs "
        "WHERE run_id = ?",
        (run_id,),
    ) as cursor:
        row = await cursor.fetchone()
    return 0.0 if row is None else float(row[0])
