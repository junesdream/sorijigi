"""The `runs` table: one row per API run, in the same SQLite file as the checkpoints.

run_id is also the LangGraph thread_id. Functions take the open aiosqlite connection.
"""

from datetime import UTC, datetime

import aiosqlite

from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.storage.users import DEMO_OWNER_ID


async def init_runs_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS runs ("
        "run_id TEXT PRIMARY KEY, input_json TEXT NOT NULL, "
        "status TEXT NOT NULL, created_at TEXT NOT NULL, total_cost_usd REAL, audio_json TEXT, "
        "catalog_id TEXT, audio_info_json TEXT, owner_id TEXT)"
    )
    async with db.execute("PRAGMA table_info(runs)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    new_columns = (
        ("total_cost_usd", "REAL"), ("audio_json", "TEXT"), ("catalog_id", "TEXT"),
        ("audio_info_json", "TEXT"), ("owner_id", "TEXT"),
    )
    for column, kind in new_columns:
        if column not in columns:  # table from an older version
            await db.execute(f"ALTER TABLE runs ADD COLUMN {column} {kind}")
    # Runs from before the login belong to the demo owner (storage/users.py).
    await db.execute("UPDATE runs SET owner_id = ? WHERE owner_id IS NULL", (DEMO_OWNER_ID,))
    await db.execute(
        "CREATE INDEX IF NOT EXISTS runs_owner ON runs (owner_id, created_at)"
    )
    await db.commit()


async def create_run(
    db: aiosqlite.Connection,
    run_id: str,
    input_json: str,
    status: RunStatus = RunStatus.CREATED,
    *,
    owner_id: str,
    catalog_id: str | None = None,
    commit: bool = True,
) -> None:
    """Insert a run of `owner_id`. `commit=False` leaves the transaction open (a catalog creates
    all its runs, and the catalog row, in one transaction: storage/catalogs.py)."""
    await db.execute(
        "INSERT INTO runs (run_id, input_json, status, created_at, catalog_id, owner_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, input_json, status.value, datetime.now(UTC).isoformat(), catalog_id, owner_id),
    )
    if commit:
        await db.commit()


_RUN_KEYS = (
    "run_id", "input_json", "status", "created_at", "audio_json", "catalog_id", "audio_info_json",
    "owner_id",
)
_RUN_COLUMNS = ", ".join(_RUN_KEYS)  # fixed names, never user input


async def get_run(db: aiosqlite.Connection, run_id: str) -> dict | None:
    async with db.execute(
        f"SELECT {_RUN_COLUMNS} FROM runs WHERE run_id = ?", (run_id,)
    ) as cursor:
        row = await cursor.fetchone()
    return None if row is None else dict(zip(_RUN_KEYS, row, strict=True))


async def list_runs(
    db: aiosqlite.Connection, owner_id: str, limit: int, offset: int,
    status: RunStatus | None = None,
) -> tuple[list[dict], int]:
    """A page of the runs of `owner_id`, newest first (run_id breaks ties), and how many runs
    match in all. There is no way to list the runs of everybody.

    Same keys as get_run. `status` keeps only the runs in that status."""
    where, args = "WHERE owner_id = ?", (owner_id,)
    if status:
        where, args = f"{where} AND status = ?", (*args, status.value)
    async with db.execute(f"SELECT COUNT(*) FROM runs {where}", args) as cursor:
        total = (await cursor.fetchone())[0]
    async with db.execute(
        f"SELECT {_RUN_COLUMNS} FROM runs {where} "
        "ORDER BY created_at DESC, run_id DESC LIMIT ? OFFSET ?",
        (*args, limit, offset),
    ) as cursor:
        rows = await cursor.fetchall()
    return [dict(zip(_RUN_KEYS, row, strict=True)) for row in rows], total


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


async def set_audio_info(db: aiosqlite.Connection, run_id: str, info_json: str) -> bool:
    """Store what AUDIO_MODE=light read from the run's audio file; False if it already has it.

    Only these properties are stored, never the audio itself."""
    cursor = await db.execute(
        "UPDATE runs SET audio_info_json = ? WHERE run_id = ? AND audio_info_json IS NULL",
        (info_json, run_id),
    )
    await db.commit()
    return cursor.rowcount == 1


async def finish_run(
    db: aiosqlite.Connection, run_id: str, status: RunStatus, total_cost_usd: float
) -> None:
    """Status and the cost so far, written whenever a stream ends (paused, done, error, cut).
    `total_cost_usd` replaces the stored one, so it must include the upload pack's cost."""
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


async def todays_cost(db: aiosqlite.Connection, owner_id: str | None = None) -> float:
    """Cost of the runs created today (UTC), of one owner or of everybody (`owner_id=None`).
    Runs that have not ended yet count as 0."""
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    where, args = "created_at >= ?", (midnight.isoformat(),)
    if owner_id is not None:
        where, args = f"{where} AND owner_id = ?", (*args, owner_id)
    async with db.execute(
        f"SELECT COALESCE(SUM(total_cost_usd), 0) FROM runs WHERE {where}", args
    ) as cursor:
        row = await cursor.fetchone()
    return float(row[0])


async def owned_run_ids(
    db: aiosqlite.Connection, owner_id: str, run_ids: list[str]
) -> set[str]:
    """Those of `run_ids` that belong to `owner_id`."""
    found: set[str] = set()
    for start in range(0, len(run_ids), 500):  # stay under SQLite's limit on parameters
        chunk = run_ids[start:start + 500]
        marks = ", ".join("?" * len(chunk))  # placeholders only, the ids are parameters
        async with db.execute(
            f"SELECT run_id FROM runs WHERE owner_id = ? AND run_id IN ({marks})",
            (owner_id, *chunk),
        ) as cursor:
            found.update(row[0] for row in await cursor.fetchall())
    return found


async def reassign_runs(db: aiosqlite.Connection, from_owner: str, to_owner: str) -> int:
    """Give every run of `from_owner` to `to_owner`; returns how many."""
    cursor = await db.execute(
        "UPDATE runs SET owner_id = ? WHERE owner_id = ?", (to_owner, from_owner)
    )
    await db.commit()
    return cursor.rowcount
