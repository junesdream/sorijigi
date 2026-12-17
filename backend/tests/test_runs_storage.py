"""The runs table of an older app.db gets the new columns on startup."""

import aiosqlite

from music_rights_agent.schemas.run import RecheckReason, RunStatus
from music_rights_agent.storage.rechecks import (
    init_rechecks_table,
    mark_rechecks,
    rechecked_run_ids,
)
from music_rights_agent.storage.runs import (
    create_run,
    get_run,
    init_runs_table,
    list_runs,
    set_audio,
    set_audio_info,
)

OWNER = "owner-1"


async def test_an_old_table_without_audio_json_still_works_and_gets_the_column(tmp_path):
    async with aiosqlite.connect(tmp_path / "old.db") as db:
        await db.execute(  # the table as it was before total_cost_usd and audio_json existed
            "CREATE TABLE runs (run_id TEXT PRIMARY KEY, input_json TEXT NOT NULL, "
            "status TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        await db.execute("INSERT INTO runs VALUES ('r1', '{}', 'created', '2026-11-27T00:00:00')")
        await db.commit()

        await init_runs_table(db)
        await init_runs_table(db)  # idempotent

        run = await get_run(db, "r1")
        assert run is not None and run["audio_json"] is None
        assert await set_audio(db, "r1", '{"hits": []}') is True
        assert await set_audio(db, "r1", '{"hits": [1]}') is False  # only the first result
        assert (await get_run(db, "r1"))["audio_json"] == '{"hits": []}'


async def test_the_light_audio_result_is_stored_once_in_its_own_column(tmp_path):
    async with aiosqlite.connect(tmp_path / "old.db") as db:
        await db.execute(  # an app.db from before audio_info_json existed
            "CREATE TABLE runs (run_id TEXT PRIMARY KEY, input_json TEXT NOT NULL, "
            "status TEXT NOT NULL, created_at TEXT NOT NULL, total_cost_usd REAL, "
            "audio_json TEXT, catalog_id TEXT)"
        )
        await db.execute(
            "INSERT INTO runs VALUES ('r1', '{}', 'created', '2026-11-27', 0, NULL, NULL)"
        )
        await db.commit()

        await init_runs_table(db)

        assert (await get_run(db, "r1"))["audio_info_json"] is None
        assert await set_audio_info(db, "r1", '{"format": "WAV"}') is True
        assert await set_audio_info(db, "r1", '{"format": "MP3"}') is False  # only the first
        assert await set_audio_info(db, "nope", "{}") is False
        run = await get_run(db, "r1")
        assert run["audio_info_json"] == '{"format": "WAV"}' and run["audio_json"] is None


async def _insert(db, run_id: str, created_at: str, status: str = "created") -> None:
    await db.execute(
        "INSERT INTO runs (run_id, input_json, status, created_at, owner_id) "
        "VALUES (?, '{}', ?, ?, ?)",
        (run_id, status, created_at, OWNER),
    )


async def test_list_runs_is_newest_first_with_the_run_id_breaking_ties(tmp_path):
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_runs_table(db)
        await _insert(db, "a", "2026-12-01T10:00:00")
        await _insert(db, "b", "2026-12-03T10:00:00")
        await _insert(db, "c", "2026-12-03T10:00:00")  # same moment as b
        await _insert(db, "d", "2026-12-02T10:00:00")

        runs, total = await list_runs(db, OWNER, limit=10, offset=0)
        page, _ = await list_runs(db, OWNER, limit=2, offset=1)

        assert [r["run_id"] for r in runs] == ["c", "b", "d", "a"] and total == 4
        assert [r["run_id"] for r in page] == ["b", "d"]
        assert set(runs[0]) == set(await get_run(db, "c"))  # the same keys as get_run


async def test_list_runs_filters_by_status_and_counts_the_matches(tmp_path):
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_runs_table(db)
        await create_run(db, "r1", "{}", owner_id=OWNER)
        await create_run(db, "r2", "{}", RunStatus.DONE, owner_id=OWNER)
        await create_run(db, "r3", "{}", RunStatus.DONE, owner_id=OWNER, catalog_id="cat")

        done, total = await list_runs(db, OWNER, limit=1, offset=0, status=RunStatus.DONE)
        none, none_total = await list_runs(
            db, OWNER, limit=5, offset=0, status=RunStatus.ERROR
        )

        assert [r["run_id"] for r in done] == ["r3"] and total == 2
        assert done[0]["catalog_id"] == "cat"
        assert none == [] and none_total == 0


async def test_rechecked_run_ids_answers_for_a_page_in_one_go(tmp_path):
    reason = RecheckReason(
        file="a.md", check_id="c1", summary="Changed.", marked_at="2026-12-03T10:00:00Z"
    )
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_rechecks_table(db)
        await mark_rechecks(db, ["r1", "r2"], reason)

        assert await rechecked_run_ids(db, ["r1", "r3"]) == {"r1"}
        assert await rechecked_run_ids(db, []) == set()
