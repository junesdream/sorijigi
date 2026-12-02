"""The `policy_checks` table: every policy check as one JSON row (the latest one is shown).

Same SQLite file as the runs. A check is inserted as `running` and updated when it ends, so a
poll can read it at any time. `status` is a column too (the JSON is the source of truth) so SQL
can find running checks. Functions take the open aiosqlite connection.
"""

from datetime import UTC, datetime

import aiosqlite
from pydantic import ValidationError

from music_rights_agent.schemas.policy_watch import PolicyCheck

INTERRUPTED = "the server stopped while the check was running"


async def init_policy_checks_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS policy_checks ("
        "check_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, cost_usd REAL NOT NULL, "
        "result_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'done')"
    )
    async with db.execute("PRAGMA table_info(policy_checks)") as cursor:
        columns = {row[1] for row in await cursor.fetchall()}
    if "status" not in columns:  # table from the first version (checks ran inside the POST)
        await db.execute("ALTER TABLE policy_checks ADD COLUMN status TEXT NOT NULL DEFAULT 'done'")
    await db.commit()


def _parse(stored: str | None) -> PolicyCheck | None:
    if stored is None:
        return None
    try:
        return PolicyCheck.model_validate_json(stored)
    except ValidationError:  # written by an older version: ignore it
        return None


async def insert_policy_check(db: aiosqlite.Connection, check: PolicyCheck) -> None:
    await db.execute(
        "INSERT INTO policy_checks (check_id, created_at, cost_usd, result_json, status) "
        "VALUES (?, ?, ?, ?, ?)",
        (check.check_id, check.created_at.isoformat(), check.cost_usd or 0.0,
         check.model_dump_json(), check.status),
    )
    await db.commit()


async def update_policy_check(db: aiosqlite.Connection, check: PolicyCheck) -> None:
    """Store the new state of a check (an unreported cost counts as 0 in the budget)."""
    await db.execute(
        "UPDATE policy_checks SET cost_usd = ?, result_json = ?, status = ? WHERE check_id = ?",
        (check.cost_usd or 0.0, check.model_dump_json(), check.status, check.check_id),
    )
    await db.commit()


async def get_policy_check(db: aiosqlite.Connection, check_id: str) -> PolicyCheck | None:
    async with db.execute(
        "SELECT result_json FROM policy_checks WHERE check_id = ?", (check_id,)
    ) as cursor:
        row = await cursor.fetchone()
    return _parse(None if row is None else row[0])


async def latest_policy_check(
    db: aiosqlite.Connection, status: str | None = None
) -> PolicyCheck | None:
    """The newest check (of this status, if given); None if there is none or it is unreadable."""
    query = "SELECT result_json FROM policy_checks "
    args: tuple = ()
    if status is not None:
        query += "WHERE status = ? "
        args = (status,)
    async with db.execute(query + "ORDER BY created_at DESC LIMIT 1", args) as cursor:
        row = await cursor.fetchone()
    return _parse(None if row is None else row[0])


async def fail_interrupted_checks(db: aiosqlite.Connection) -> None:
    """Checks still `running` at startup lost their task with the old process: mark them."""
    async with db.execute("SELECT check_id FROM policy_checks WHERE status = 'running'") as cursor:
        ids = [row[0] for row in await cursor.fetchall()]
    for check_id in ids:
        check = await get_policy_check(db, check_id)
        if check is None:  # unreadable row: only the column can be fixed
            await db.execute(
                "UPDATE policy_checks SET status = 'error' WHERE check_id = ?", (check_id,)
            )
            await db.commit()
            continue
        failed = check.model_copy(
            update={"status": "error", "error": INTERRUPTED, "finished_at": datetime.now(UTC)}
        )
        await update_policy_check(db, failed)


async def policy_cost_today(db: aiosqlite.Connection) -> float:
    """Cost of the policy checks started today (UTC)."""
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    async with db.execute(
        "SELECT COALESCE(SUM(cost_usd), 0) FROM policy_checks WHERE created_at >= ?",
        (midnight.isoformat(),),
    ) as cursor:
        row = await cursor.fetchone()
    return float(row[0])
