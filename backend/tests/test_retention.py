"""The retention command deletes old runs with their checkpoints, packs, marks and catalogs."""

from datetime import UTC, datetime, timedelta

import pytest
from langgraph.checkpoint.base import empty_checkpoint
from pydantic import ValidationError

from music_rights_agent.config import Settings
from music_rights_agent.schemas.run import RecheckReason
from music_rights_agent.storage.catalogs import create_catalog
from music_rights_agent.storage.checkpoints import open_checkpointer
from music_rights_agent.storage.rechecks import mark_rechecks, rechecked_run_ids
from music_rights_agent.storage.retention import purge_old_runs
from music_rights_agent.storage.runs import create_run, get_run
from music_rights_agent.storage.schema import init_tables
from music_rights_agent.storage.upload_packs import get_pack_json, save_pack_json

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)
OLD = NOW - timedelta(days=91)
RECENT = NOW - timedelta(days=89)


def config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}


async def has_state(saver, run_id: str) -> bool:
    return await saver.aget_tuple(config(run_id)) is not None


async def add_run(saver, run_id: str, created: datetime, catalog_id: str | None = None) -> None:
    """A run with a checkpoint, a pack, a recheck mark and an audio job, created at `created`."""
    db = saver.conn
    if catalog_id is None:
        await create_run(db, run_id, "{}", owner_id="u1")
    await db.execute("UPDATE runs SET created_at = ? WHERE run_id = ?",
                     (created.isoformat(), run_id))
    await db.commit()
    await saver.aput(config(run_id), empty_checkpoint(), {}, {})
    await save_pack_json(db, run_id, '{"cost_usd": 0.02}')
    reason = RecheckReason(file="spotify.md", check_id="c1", summary="s", marked_at=NOW)
    await mark_rechecks(db, [run_id], reason)
    await db.execute(  # a raw row: retention deletes by run_id and never reads the JSON
        "INSERT INTO audio_jobs (job_id, run_id, created_at, status, job_json) "
        "VALUES (?, ?, ?, 'done', '{}')",
        (f"job-{run_id}", run_id, created.isoformat()),
    )
    await db.commit()


async def audio_job_runs(db) -> set[str]:
    async with db.execute("SELECT run_id FROM audio_jobs") as cursor:
        return {row[0] for row in await cursor.fetchall()}


@pytest.fixture
async def saver(tmp_path):
    async with open_checkpointer(tmp_path / "app.db") as saver:
        await saver.setup()
        await init_tables(saver.conn)
        yield saver


async def test_an_old_run_goes_with_everything_stored_for_it(saver) -> None:
    await add_run(saver, "old", OLD)
    await add_run(saver, "recent", RECENT)

    result = await purge_old_runs(saver, 90, now=NOW)

    db = saver.conn
    assert (result.runs, result.dry_run) == (1, False)
    assert await get_run(db, "old") is None and not await has_state(saver, "old")
    assert await get_pack_json(db, "old") is None
    assert await rechecked_run_ids(db, ["old", "recent"]) == {"recent"}
    assert await get_run(db, "recent") is not None and await has_state(saver, "recent")
    assert await get_pack_json(db, "recent") is not None
    assert await audio_job_runs(db) == {"recent"}


async def test_a_catalog_goes_only_when_none_of_its_runs_is_left(saver) -> None:
    db = saver.conn
    await create_catalog(db, "gone", "u1", 1.0, [("g1", "{}"), ("g2", "{}")])
    await create_catalog(db, "kept", "u1", 1.0, [("k1", "{}"), ("k2", "{}")])
    await db.execute("UPDATE catalogs SET created_at = ?", (OLD.isoformat(),))
    for run_id, created in (("g1", OLD), ("g2", OLD), ("k1", OLD), ("k2", RECENT)):
        await add_run(saver, run_id, created, catalog_id="x")

    result = await purge_old_runs(saver, 90, now=NOW)

    async with db.execute("SELECT catalog_id FROM catalogs") as cursor:
        assert [row[0] for row in await cursor.fetchall()] == ["kept"]
    assert (result.runs, result.catalogs) == (3, 1)
    assert await get_run(db, "k2") is not None


async def test_a_dry_run_counts_and_deletes_nothing(saver) -> None:
    await create_catalog(saver.conn, "cat", "u1", 1.0, [("c1", "{}")])
    await saver.conn.execute("UPDATE catalogs SET created_at = ?", (OLD.isoformat(),))
    await add_run(saver, "c1", OLD, catalog_id="cat")

    result = await purge_old_runs(saver, 90, dry_run=True, now=NOW)

    assert (result.runs, result.catalogs, result.dry_run) == (1, 1, True)
    assert await get_run(saver.conn, "c1") is not None and await has_state(saver, "c1")


async def test_a_fresh_database_without_tables_is_no_error(tmp_path) -> None:
    async with open_checkpointer(tmp_path / "empty.db") as saver:
        result = await purge_old_runs(saver, 90, now=NOW)

    assert (result.runs, result.catalogs) == (0, 0)


async def test_less_than_one_day_is_refused(saver) -> None:
    with pytest.raises(ValueError, match="at least 1 day"):
        await purge_old_runs(saver, 0, now=NOW)


def test_the_default_retention_is_90_days_and_at_least_one() -> None:
    assert Settings(_env_file=None).run_retention_days == 90
    with pytest.raises(ValidationError):
        Settings(_env_file=None, run_retention_days=0)
