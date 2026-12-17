"""Catalog tables: created together with their runs, all or nothing; old databases are migrated."""

import aiosqlite
import pytest

from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.storage.catalogs import (
    catalog_run_ids,
    catalog_spent,
    create_catalog,
    get_catalog,
    init_catalogs_table,
)
from music_rights_agent.storage.runs import create_run, finish_run, get_run, init_runs_table

OWNER = "owner-1"


@pytest.fixture
async def db(tmp_path):
    async with aiosqlite.connect(tmp_path / "app.db") as connection:
        await init_runs_table(connection)
        await init_catalogs_table(connection)
        yield connection


async def test_a_catalog_and_its_runs_are_stored_in_upload_order(db) -> None:
    runs = [("r2", "{}"), ("r1", "{}"), ("r3", "{}")]  # ids are not sorted: order is by insert

    await create_catalog(db, "c1", OWNER, 0.5, runs)

    catalog = await get_catalog(db, "c1")
    assert catalog is not None and catalog["budget_usd"] == 0.5
    assert await catalog_run_ids(db, "c1") == ["r2", "r1", "r3"]
    run = await get_run(db, "r1")
    assert run is not None and run["catalog_id"] == "c1" and run["status"] == "created"


async def test_nothing_is_stored_when_one_run_cannot_be_inserted(db) -> None:
    await create_run(db, "taken", "{}", owner_id=OWNER)

    with pytest.raises(aiosqlite.IntegrityError):
        await create_catalog(db, "c1", OWNER, 1.0, [("fresh", "{}"), ("taken", "{}")])

    assert await get_catalog(db, "c1") is None
    assert await get_run(db, "fresh") is None
    assert await catalog_run_ids(db, "c1") == []


async def test_unknown_catalog_is_none(db) -> None:
    assert await get_catalog(db, "nope") is None
    assert await catalog_run_ids(db, "nope") == []


async def test_spent_sums_the_stored_costs_of_the_catalogs_runs_only(db) -> None:
    await create_catalog(db, "c1", OWNER, 1.0, [("a", "{}"), ("b", "{}"), ("c", "{}")])
    await create_catalog(db, "c2", OWNER, 1.0, [("d", "{}")])
    await finish_run(db, "a", RunStatus.DONE, 0.25)
    await finish_run(db, "b", RunStatus.REVIEW_REQUIRED, 0.5)  # "c" has not ended: counts 0
    await finish_run(db, "d", RunStatus.DONE, 9.0)
    await create_run(db, "single", "{}", owner_id=OWNER)
    await finish_run(db, "single", RunStatus.DONE, 9.0)

    assert await catalog_spent(db, "c1") == pytest.approx(0.75)
    assert await catalog_spent(db, "c2") == 9.0
    assert await catalog_spent(db, "nope") == 0.0


async def test_an_old_runs_table_gets_the_catalog_column(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "old.db") as db:
        await db.execute(  # the table before catalog_id existed
            "CREATE TABLE runs (run_id TEXT PRIMARY KEY, input_json TEXT NOT NULL, "
            "status TEXT NOT NULL, created_at TEXT NOT NULL, total_cost_usd REAL, "
            "audio_json TEXT)"
        )
        await db.execute(
            "INSERT INTO runs VALUES ('r1', '{}', 'created', '2026-11-27T00:00:00', NULL, NULL)"
        )
        await db.commit()

        await init_runs_table(db)
        await init_runs_table(db)  # idempotent
        await init_catalogs_table(db)
        await init_catalogs_table(db)

        run = await get_run(db, "r1")
        assert run is not None and run["catalog_id"] is None  # a single run, no catalog
        await create_catalog(db, "c1", OWNER, 1.0, [("r2", "{}")])
        assert await catalog_run_ids(db, "c1") == ["r2"]
