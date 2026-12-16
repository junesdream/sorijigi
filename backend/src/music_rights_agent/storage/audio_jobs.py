"""The `audio_jobs` table: every audio check as one JSON row (the latest one of a run is shown).

Same SQLite file as the runs. A job is inserted as `queued` and updated as its stages finish, so a
poll can read it at any time. `status` and `run_id` are columns too (the JSON is the source of
truth) so SQL can find a run's jobs and the running ones. Only results are stored, never the
audio. Functions take the open aiosqlite connection.
"""

from datetime import UTC, datetime

import aiosqlite
from pydantic import ValidationError

from music_rights_agent.schemas.audio_check import AudioJob

INTERRUPTED = "The server stopped while the audio was being checked."


async def init_audio_jobs_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS audio_jobs ("
        "job_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, created_at TEXT NOT NULL, "
        "status TEXT NOT NULL, job_json TEXT NOT NULL)"
    )
    await db.execute("CREATE INDEX IF NOT EXISTS audio_jobs_run ON audio_jobs (run_id)")
    await db.commit()


def _parse(stored: str | None) -> AudioJob | None:
    if stored is None:
        return None
    try:
        return AudioJob.model_validate_json(stored)
    except ValidationError:  # written by an older version: ignore it
        return None


async def insert_audio_job(db: aiosqlite.Connection, job: AudioJob) -> None:
    await db.execute(
        "INSERT INTO audio_jobs (job_id, run_id, created_at, status, job_json) "
        "VALUES (?, ?, ?, ?, ?)",
        (job.job_id, job.run_id, job.created_at.isoformat(), job.status, job.model_dump_json()),
    )
    await db.commit()


async def update_audio_job(db: aiosqlite.Connection, job: AudioJob) -> None:
    await db.execute(
        "UPDATE audio_jobs SET status = ?, job_json = ? WHERE job_id = ?",
        (job.status, job.model_dump_json(), job.job_id),
    )
    await db.commit()


async def get_audio_job(db: aiosqlite.Connection, job_id: str) -> AudioJob | None:
    async with db.execute("SELECT job_json FROM audio_jobs WHERE job_id = ?", (job_id,)) as cursor:
        row = await cursor.fetchone()
    return _parse(row[0]) if row else None


async def latest_audio_job(db: aiosqlite.Connection, run_id: str) -> AudioJob | None:
    """The newest job of a run (a failed one can be followed by another)."""
    async with db.execute(
        "SELECT job_json FROM audio_jobs WHERE run_id = ? ORDER BY created_at DESC, job_id DESC "
        "LIMIT 1", (run_id,),
    ) as cursor:
        row = await cursor.fetchone()
    return _parse(row[0]) if row else None


async def fail_interrupted_jobs(db: aiosqlite.Connection) -> int:
    """At start: a job still queued or running lost its task (and its upload) with the old
    process. Mark it failed so the page does not wait for it; returns how many."""
    async with db.execute(
        "SELECT job_json FROM audio_jobs WHERE status IN ('queued', 'running')"
    ) as cursor:
        rows = await cursor.fetchall()
    count = 0
    for (stored,) in rows:
        job = _parse(stored)
        if job is None:
            continue
        failed = job.model_copy(update={
            "status": "failed", "error": INTERRUPTED, "finished_at": datetime.now(UTC)})
        await update_audio_job(db, failed)
        count += 1
    return count
