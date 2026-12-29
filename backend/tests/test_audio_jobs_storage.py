"""The audio_jobs table: insert, update, read, the latest job of a run, restart handling."""

from datetime import UTC, datetime, timedelta

import aiosqlite

from music_rights_agent.schemas.audio_check import AudioJob, LandmarkStage
from music_rights_agent.storage.audio_jobs import (
    INTERRUPTED,
    fail_interrupted_jobs,
    get_audio_job,
    init_audio_jobs_table,
    insert_audio_job,
    latest_audio_job,
    update_audio_job,
)

NOW = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)


def job(job_id: str, run_id: str = "r1", status: str = "queued", minutes: int = 0, **kwargs):
    return AudioJob(job_id=job_id, run_id=run_id, status=status, expected_stages=["B"],
                    created_at=NOW + timedelta(minutes=minutes), **kwargs)


async def test_a_job_is_stored_updated_and_read_back_with_its_stages(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "jobs.db") as db:
        await init_audio_jobs_table(db)
        await init_audio_jobs_table(db)  # idempotent
        await insert_audio_job(db, job("j1"))
        assert (await get_audio_job(db, "j1")).status == "queued"

        running = job("j1", status="running", stages=[LandmarkStage(status="done")])
        await update_audio_job(db, running)

        again = await get_audio_job(db, "j1")
        assert again.status == "running" and again.stages[0].stage == "B"
        assert await get_audio_job(db, "nope") is None


async def test_the_latest_job_of_a_run_is_the_newest_one(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "jobs.db") as db:
        await init_audio_jobs_table(db)
        await insert_audio_job(db, job("old", status="failed", minutes=0, error="x"))
        await insert_audio_job(db, job("new", minutes=5))
        await insert_audio_job(db, job("other", run_id="r2", minutes=9))

        assert (await latest_audio_job(db, "r1")).job_id == "new"
        assert (await latest_audio_job(db, "r2")).job_id == "other"
        assert await latest_audio_job(db, "r3") is None


async def test_a_row_this_version_cannot_read_is_ignored(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "jobs.db") as db:
        await init_audio_jobs_table(db)
        await db.execute(
            "INSERT INTO audio_jobs VALUES ('old', 'r1', ?, 'done', '{\"old\": true}')",
            (NOW.isoformat(),),
        )
        await db.commit()

        assert await get_audio_job(db, "old") is None
        assert await latest_audio_job(db, "r1") is None


async def test_at_start_a_queued_or_running_job_is_failed_and_the_others_are_left(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "jobs.db") as db:
        await init_audio_jobs_table(db)
        await insert_audio_job(db, job("q", status="queued"))
        await insert_audio_job(db, job("r", run_id="r2", status="running",
                                       stages=[LandmarkStage(status="done")]))
        await insert_audio_job(db, job("d", run_id="r3", status="done"))

        assert await fail_interrupted_jobs(db) == 2

        for job_id in ("q", "r"):
            failed = await get_audio_job(db, job_id)
            assert failed.status == "failed" and failed.error == INTERRUPTED
            assert failed.finished_at is not None
        assert len((await get_audio_job(db, "r")).stages) == 1  # what finished is kept
        assert (await get_audio_job(db, "d")).status == "done"
        assert await fail_interrupted_jobs(db) == 0
