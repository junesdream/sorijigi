"""The `policy_checks` table: every policy check as one JSON row (the latest one is shown).

Same SQLite file as the runs. Functions take the open aiosqlite connection.
"""

from datetime import UTC, datetime

import aiosqlite


async def init_policy_checks_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS policy_checks ("
        "check_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, cost_usd REAL NOT NULL, "
        "result_json TEXT NOT NULL)"
    )
    await db.commit()


async def save_policy_check(
    db: aiosqlite.Connection, check_id: str, created_at: datetime, cost_usd: float | None,
    result_json: str,
) -> None:
    """Store a finished check (an unreported cost counts as 0 in the budget)."""
    await db.execute(
        "INSERT INTO policy_checks (check_id, created_at, cost_usd, result_json) "
        "VALUES (?, ?, ?, ?)",
        (check_id, created_at.isoformat(), cost_usd or 0.0, result_json),
    )
    await db.commit()


async def latest_policy_check_json(db: aiosqlite.Connection) -> str | None:
    async with db.execute(
        "SELECT result_json FROM policy_checks ORDER BY created_at DESC LIMIT 1"
    ) as cursor:
        row = await cursor.fetchone()
    return None if row is None else row[0]


async def policy_cost_today(db: aiosqlite.Connection) -> float:
    """Cost of the policy checks started today (UTC)."""
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    async with db.execute(
        "SELECT COALESCE(SUM(cost_usd), 0) FROM policy_checks WHERE created_at >= ?",
        (midnight.isoformat(),),
    ) as cursor:
        row = await cursor.fetchone()
    return float(row[0])
