"""The `run_rechecks` table: runs whose report cites a policy that changed after the report.

One row per run and policy file (a later accepted change of the same file replaces the reason).
A row is only a mark for a person: it never changes the run, its report or the checkpoint.
Functions take the open aiosqlite connection.
"""

import aiosqlite

from music_rights_agent.schemas.run import RecheckReason


async def init_rechecks_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS run_rechecks ("
        "run_id TEXT NOT NULL, file TEXT NOT NULL, source TEXT, title TEXT, "
        "check_id TEXT NOT NULL, summary TEXT NOT NULL, marked_at TEXT NOT NULL, "
        "PRIMARY KEY (run_id, file))"
    )
    await db.commit()


async def mark_rechecks(
    db: aiosqlite.Connection, run_ids: list[str], reason: RecheckReason
) -> None:
    """Mark every run (one transaction); marking a run again for the same file is harmless."""
    await db.executemany(
        "INSERT OR REPLACE INTO run_rechecks "
        "(run_id, file, source, title, check_id, summary, marked_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (run_id, reason.file, reason.source, reason.title, reason.check_id, reason.summary,
             reason.marked_at.isoformat())
            for run_id in run_ids
        ],
    )
    await db.commit()


async def list_rechecks(db: aiosqlite.Connection, run_id: str) -> list[RecheckReason]:
    """The reasons of one run, oldest first."""
    async with db.execute(
        "SELECT file, source, title, check_id, summary, marked_at FROM run_rechecks "
        "WHERE run_id = ? ORDER BY marked_at, file",
        (run_id,),
    ) as cursor:
        rows = await cursor.fetchall()
    keys = ("file", "source", "title", "check_id", "summary", "marked_at")
    return [RecheckReason(**dict(zip(keys, row, strict=True))) for row in rows]


async def rechecked_run_ids(db: aiosqlite.Connection, run_ids: list[str]) -> set[str]:
    """Which of these runs carry at least one mark (one query for a whole page of runs)."""
    if not run_ids:
        return set()
    marks = ", ".join("?" * len(run_ids))  # placeholders only, the ids are bound
    async with db.execute(
        f"SELECT DISTINCT run_id FROM run_rechecks WHERE run_id IN ({marks})", run_ids
    ) as cursor:
        return {row[0] for row in await cursor.fetchall()}
