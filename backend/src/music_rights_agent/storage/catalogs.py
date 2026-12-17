"""The `catalogs` table: one row per uploaded catalog, in the same SQLite file as the runs.

A catalog owns its runs through `runs.catalog_id`; there is no second copy of any run data.
Functions take the open aiosqlite connection.
"""

from datetime import UTC, datetime

import aiosqlite

from music_rights_agent.storage.runs import create_run
from music_rights_agent.storage.users import DEMO_OWNER_ID


async def init_catalogs_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS catalogs ("
        "catalog_id TEXT PRIMARY KEY, budget_usd REAL NOT NULL, created_at TEXT NOT NULL, "
        "owner_id TEXT)"
    )
    async with db.execute("PRAGMA table_info(catalogs)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    if "owner_id" not in columns:  # table from before the login
        await db.execute("ALTER TABLE catalogs ADD COLUMN owner_id TEXT")
    await db.execute("UPDATE catalogs SET owner_id = ? WHERE owner_id IS NULL", (DEMO_OWNER_ID,))
    await db.commit()


async def create_catalog(
    db: aiosqlite.Connection, catalog_id: str, owner_id: str, budget_usd: float,
    runs: list[tuple[str, str]],
) -> None:
    """Store the catalog and one run per (run_id, input_json), all of `owner_id`, all or
    nothing."""
    try:
        await db.execute(
            "INSERT INTO catalogs (catalog_id, budget_usd, created_at, owner_id) "
            "VALUES (?, ?, ?, ?)",
            (catalog_id, budget_usd, datetime.now(UTC).isoformat(), owner_id),
        )
        for run_id, input_json in runs:
            await create_run(
                db, run_id, input_json, owner_id=owner_id, catalog_id=catalog_id, commit=False
            )
        await db.commit()
    except BaseException:
        await db.rollback()
        raise


async def get_catalog(db: aiosqlite.Connection, catalog_id: str) -> dict | None:
    async with db.execute(
        "SELECT catalog_id, budget_usd, created_at, owner_id FROM catalogs WHERE catalog_id = ?",
        (catalog_id,),
    ) as cursor:
        row = await cursor.fetchone()
    if row is None:
        return None
    return dict(zip(("catalog_id", "budget_usd", "created_at", "owner_id"), row, strict=True))


async def catalog_run_ids(db: aiosqlite.Connection, catalog_id: str) -> list[str]:
    """The ids of the catalog's runs in upload order (the rows of the CSV)."""
    async with db.execute(
        "SELECT run_id FROM runs WHERE catalog_id = ? ORDER BY rowid", (catalog_id,)
    ) as cursor:
        return [row[0] for row in await cursor.fetchall()]


async def catalog_spent(db: aiosqlite.Connection, catalog_id: str) -> float:
    """Cost of the catalog's runs that have ended a stream. Running ones count as 0."""
    async with db.execute(
        "SELECT COALESCE(SUM(total_cost_usd), 0) FROM runs WHERE catalog_id = ?", (catalog_id,)
    ) as cursor:
        row = await cursor.fetchone()
    return float(row[0])


async def reassign_catalogs(db: aiosqlite.Connection, from_owner: str, to_owner: str) -> int:
    """Give every catalog of `from_owner` to `to_owner`; returns how many."""
    cursor = await db.execute(
        "UPDATE catalogs SET owner_id = ? WHERE owner_id = ?", (to_owner, from_owner)
    )
    await db.commit()
    return cursor.rowcount
