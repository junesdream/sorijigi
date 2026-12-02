"""The policy_checks and run_rechecks tables: migration of an older table, marks per run."""

from datetime import UTC, datetime

import aiosqlite

from music_rights_agent.schemas.policy_watch import PolicyCheck, PolicyCheckSummary
from music_rights_agent.schemas.run import RecheckReason
from music_rights_agent.storage.policy_checks import (
    INTERRUPTED,
    fail_interrupted_checks,
    get_policy_check,
    init_policy_checks_table,
    insert_policy_check,
    latest_policy_check,
    update_policy_check,
)
from music_rights_agent.storage.rechecks import init_rechecks_table, list_rechecks, mark_rechecks

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def check(check_id: str, status="done", created_at=NOW) -> PolicyCheck:
    summary = PolicyCheckSummary(
        total=0, unchanged=0, changed=0, relevant=0, not_comparable=0, errors=0
    )
    return PolicyCheck(
        check_id=check_id, status=status, created_at=created_at, model="m/agent",
        summary=summary if status == "done" else None,
    )


async def test_a_table_from_the_first_version_gets_the_status_column(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "old.db") as db:
        await db.execute(  # the table when the check still ran inside the POST
            "CREATE TABLE policy_checks (check_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
            "cost_usd REAL NOT NULL, result_json TEXT NOT NULL)"
        )
        await db.execute(
            "INSERT INTO policy_checks VALUES ('old', ?, 0, ?)",
            (NOW.isoformat(), check("old").model_dump_json()),
        )
        await db.commit()

        await init_policy_checks_table(db)
        await init_policy_checks_table(db)  # idempotent

        old = await latest_policy_check(db, status="done")
        assert old is not None and old.check_id == "old" and old.status == "done"


async def test_a_check_is_inserted_as_running_and_updated_when_it_ends(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_policy_checks_table(db)
        running = check("c1", status="running")
        await insert_policy_check(db, running)
        assert (await get_policy_check(db, "c1")).status == "running"
        assert await latest_policy_check(db, status="done") is None

        await update_policy_check(db, check("c1").model_copy(update={"cost_usd": 0.5}))

        done = await latest_policy_check(db, status="done")
        assert done is not None and done.cost_usd == 0.5
        assert await get_policy_check(db, "other") is None


async def test_the_latest_check_is_the_newest_by_start_time(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_policy_checks_table(db)
        await insert_policy_check(db, check("new", created_at=NOW))
        await insert_policy_check(db, check("older", created_at=NOW.replace(day=1)))

        assert (await latest_policy_check(db)).check_id == "new"


async def test_only_running_checks_are_failed_at_startup(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_policy_checks_table(db)
        await insert_policy_check(db, check("lost", status="running"))
        await insert_policy_check(db, check("fine"))
        await db.execute(  # a running row that no version can read any more
            "INSERT INTO policy_checks VALUES ('junk', ?, 0, 'not json', 'running')",
            (NOW.isoformat(),),
        )
        await db.commit()

        await fail_interrupted_checks(db)

        lost = await get_policy_check(db, "lost")
        assert lost.status == "error" and lost.error == INTERRUPTED and lost.finished_at
        assert (await get_policy_check(db, "fine")).status == "done"
        async with db.execute("SELECT status FROM policy_checks WHERE check_id = 'junk'") as cur:
            assert (await cur.fetchone())[0] == "error"


def reason(file="a.md", check_id="c1", summary="Changed.") -> RecheckReason:
    return RecheckReason(
        file=file, source="spotify", title="T", check_id=check_id, summary=summary, marked_at=NOW
    )


async def test_runs_are_marked_per_file_and_a_later_mark_replaces_the_reason(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_rechecks_table(db)
        await init_rechecks_table(db)  # idempotent
        await mark_rechecks(db, ["r1", "r2"], reason("a.md"))
        await mark_rechecks(db, ["r1"], reason("b.md"))
        await mark_rechecks(db, ["r1"], reason("a.md", check_id="c2", summary="Again."))
        await mark_rechecks(db, [], reason("c.md"))  # nothing to mark

        r1 = await list_rechecks(db, "r1")
        assert [(r.file, r.check_id, r.summary) for r in r1] == [
            ("a.md", "c2", "Again."), ("b.md", "c1", "Changed."),
        ]
        assert [r.file for r in await list_rechecks(db, "r2")] == ["a.md"]
        assert await list_rechecks(db, "r3") == []
