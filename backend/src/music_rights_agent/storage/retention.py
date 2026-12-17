"""Retention: delete runs older than RUN_RETENTION_DAYS with everything stored for them.

    uv run python -m music_rights_agent.storage.retention            # RUN_RETENTION_DAYS (90)
    uv run python -m music_rights_agent.storage.retention --days 30 --dry-run

A run is deleted with its checkpoints (the graph state holds the unmasked track input, notes
included), its upload pack and its recheck marks; a catalog goes once none of its runs is left.
Accounts and policy checks stay (a policy check holds no user data). Deleted pages are
overwritten (`secure_delete`), so the text does not linger in the file. Safe while the server
runs: it only touches runs older than a day, and SQLite serializes the writes. The container
runs it at every server start (docker-entrypoint.sh); by hand: docs/design/deployment.md.
LangSmith traces are not touched here: LangSmith deletes them itself
(docs/design/security.md#retention).
"""

import argparse
import asyncio
from datetime import UTC, datetime, timedelta

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import BaseModel

from music_rights_agent.config import get_settings
from music_rights_agent.storage.catalogs import init_catalogs_table
from music_rights_agent.storage.checkpoints import open_checkpointer
from music_rights_agent.storage.rechecks import init_rechecks_table
from music_rights_agent.storage.runs import init_runs_table
from music_rights_agent.storage.upload_packs import init_upload_packs_table


class PurgeResult(BaseModel):
    cutoff: datetime  # runs created before this were deleted (or would be, in a dry run)
    runs: int
    catalogs: int
    dry_run: bool


async def _old_run_ids(saver: AsyncSqliteSaver, cutoff: datetime) -> list[str]:
    async with saver.conn.execute(
        "SELECT run_id FROM runs WHERE created_at < ? ORDER BY created_at", (cutoff.isoformat(),)
    ) as cursor:
        return [row[0] for row in await cursor.fetchall()]


async def _emptied_catalog_ids(saver: AsyncSqliteSaver, cutoff: datetime) -> list[str]:
    """Catalogs created before the cutoff with no run created after it: empty after the purge."""
    async with saver.conn.execute(
        "SELECT catalog_id FROM catalogs WHERE created_at < ? AND NOT EXISTS (SELECT 1 FROM runs "
        "WHERE runs.catalog_id = catalogs.catalog_id AND runs.created_at >= ?)",
        (cutoff.isoformat(), cutoff.isoformat()),
    ) as cursor:
        return [row[0] for row in await cursor.fetchall()]


async def purge_old_runs(
    saver: AsyncSqliteSaver, days: int, *, dry_run: bool = False, now: datetime | None = None
) -> PurgeResult:
    """Delete the runs created more than `days` days before `now` (UTC) and what belongs to them.

    Uses the checkpointer's own delete for the graph state (checkpoints and pending writes), so
    the layout of LangGraph's tables is not repeated here."""
    if days < 1:
        raise ValueError("the retention needs at least 1 day (the daily budgets sum today's runs)")
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    db = saver.conn
    for init in (init_runs_table, init_catalogs_table, init_upload_packs_table,
                 init_rechecks_table):
        await init(db)  # a database that never saw a server start has no tables yet
    await saver.setup()
    run_ids = await _old_run_ids(saver, cutoff)
    catalog_ids = await _emptied_catalog_ids(saver, cutoff)
    result = PurgeResult(cutoff=cutoff, runs=len(run_ids), catalogs=len(catalog_ids),
                         dry_run=dry_run)
    if dry_run:
        return result
    await db.execute("PRAGMA secure_delete = ON")  # this connection overwrites what it deletes
    for run_id in run_ids:
        await db.execute("DELETE FROM upload_packs WHERE run_id = ?", (run_id,))
        await db.execute("DELETE FROM run_rechecks WHERE run_id = ?", (run_id,))
        await db.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
        # run_id is the thread_id. The saver shares the connection and commits, so each run goes
        # in one transaction: a stop halfway leaves whole runs, never a run without its state.
        await saver.adelete_thread(run_id)
    await db.executemany(
        "DELETE FROM catalogs WHERE catalog_id = ?", [(cid,) for cid in catalog_ids]
    )
    await db.commit()
    return result


async def _run(days: int, dry_run: bool) -> PurgeResult:
    async with open_checkpointer(get_settings().checkpoint_db) as saver:
        return await purge_old_runs(saver, days, dry_run=dry_run)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--days", type=int, default=None,
                        help="keep this many days (default RUN_RETENTION_DAYS)")
    parser.add_argument("--dry-run", action="store_true", help="only count, delete nothing")
    args = parser.parse_args()
    days = args.days if args.days is not None else get_settings().run_retention_days
    if days < 1:
        parser.error("--days needs at least 1")
    result = asyncio.run(_run(days, args.dry_run))
    verb = "would delete" if result.dry_run else "deleted"
    print(f"{verb} {result.runs} runs and {result.catalogs} catalogs created before "
          f"{result.cutoff:%Y-%m-%d %H:%M} UTC")


if __name__ == "__main__":
    main()
