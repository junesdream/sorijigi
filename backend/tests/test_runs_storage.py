"""The runs table of an older app.db gets the new columns on startup."""

import aiosqlite

from music_rights_agent.storage.runs import get_run, init_runs_table, set_audio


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
