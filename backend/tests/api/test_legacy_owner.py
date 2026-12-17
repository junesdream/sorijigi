"""The demo owner, runs from before the login, and the operator commands for accounts."""

import aiosqlite
import pytest
from conftest import EMAIL, PASSWORD, VALID
from fastapi_users.schemas import BaseUserCreate

from music_rights_agent.auth.admin import AdminError, claim_demo, set_password
from music_rights_agent.auth.db import SqliteUserDatabase
from music_rights_agent.auth.manager import UserManager
from music_rights_agent.storage.catalogs import create_catalog, get_catalog, init_catalogs_table
from music_rights_agent.storage.runs import create_run, get_run, init_runs_table, list_runs
from music_rights_agent.storage.users import (
    DEMO_OWNER_ID,
    ensure_demo_user,
    get_user,
    get_user_by_email,
    init_users_table,
)


def run_of(client) -> str:
    return client.post("/runs", json=VALID).json()["run_id"]


async def test_runs_and_catalogs_from_before_the_login_go_to_the_demo_owner(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "old.db") as db:
        await db.execute(  # tables as they were before owner_id existed
            "CREATE TABLE runs (run_id TEXT PRIMARY KEY, input_json TEXT NOT NULL, "
            "status TEXT NOT NULL, created_at TEXT NOT NULL, total_cost_usd REAL, "
            "audio_json TEXT, catalog_id TEXT, audio_info_json TEXT)"
        )
        await db.execute(
            "CREATE TABLE catalogs (catalog_id TEXT PRIMARY KEY, budget_usd REAL NOT NULL, "
            "created_at TEXT NOT NULL)"
        )
        await db.execute("INSERT INTO runs VALUES ('r1', '{}', 'done', '2026-12-01', 0.1, "
                         "NULL, 'c1', NULL)")
        await db.execute("INSERT INTO catalogs VALUES ('c1', 1.0, '2026-12-01')")
        await db.commit()

        await init_runs_table(db)
        await init_catalogs_table(db)
        await init_runs_table(db)  # idempotent

        assert (await get_run(db, "r1"))["owner_id"] == DEMO_OWNER_ID
        assert (await get_catalog(db, "c1"))["owner_id"] == DEMO_OWNER_ID
        runs, total = await list_runs(db, DEMO_OWNER_ID, limit=10, offset=0)
        assert total == 1 and runs[0]["run_id"] == "r1"
        assert await list_runs(db, "somebody", limit=10, offset=0) == ([], 0)


async def test_the_demo_owner_is_created_once_and_cannot_log_in(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_users_table(db)
        hashes = []

        def hasher(password: str) -> str:
            hashes.append(password)
            return "hash"

        await ensure_demo_user(db, hasher)
        await ensure_demo_user(db, hasher)

        demo = await get_user(db, DEMO_OWNER_ID)
        assert demo["is_active"] is False and demo["hashed_password"] == "hash"
        assert len(hashes) == 1 and len(hashes[0]) >= 32  # a random password, thrown away


def test_with_auth_off_the_demo_owner_sees_the_legacy_runs(make_client) -> None:
    client = make_client(access_code="", auth_disabled=True)
    run_id = run_of(client)

    run = client.portal.call(get_run, client.app.state.db, run_id)

    listed = [r["run_id"] for r in client.get("/runs").json()["runs"]]
    assert run["owner_id"] == DEMO_OWNER_ID and listed == [run_id]


async def test_claim_demo_moves_the_legacy_runs_to_an_account(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_users_table(db)
        await init_runs_table(db)
        await init_catalogs_table(db)
        manager = UserManager(SqliteUserDatabase(db), "s" * 32)
        user = await manager.create(BaseUserCreate(email=EMAIL, password=PASSWORD), safe=True)
        await create_catalog(db, "c1", DEMO_OWNER_ID, 1.0, [("r1", "{}")])
        await create_run(db, "r2", "{}", owner_id="somebody-else")

        assert await claim_demo(db, EMAIL.upper()) == (1, 1)
        assert await claim_demo(db, EMAIL) == (0, 0)  # nothing left to claim

        assert (await get_run(db, "r1"))["owner_id"] == str(user.id)
        assert (await get_catalog(db, "c1"))["owner_id"] == str(user.id)
        assert (await get_run(db, "r2"))["owner_id"] == "somebody-else"
        with pytest.raises(AdminError, match="no account"):
            await claim_demo(db, "nobody@example.com")


async def test_set_password_changes_the_hash_and_checks_the_length(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_users_table(db)
        manager = UserManager(SqliteUserDatabase(db), "s" * 32)
        await manager.create(BaseUserCreate(email=EMAIL, password=PASSWORD), safe=True)
        before = (await get_user_by_email(db, EMAIL))["hashed_password"]

        await set_password(db, EMAIL, "a-brand-new-password")

        after = (await get_user_by_email(db, EMAIL))["hashed_password"]
        assert after != before and after.startswith("$argon2id$")
        for bad in ("short", "x" * 129):
            with pytest.raises(AdminError, match="characters"):
                await set_password(db, EMAIL, bad)
        with pytest.raises(AdminError, match="no account"):
            await set_password(db, "demo@demo.invalid", "a-brand-new-password")


def test_a_new_password_logs_in_and_the_old_one_does_not(make_client) -> None:
    client = make_client()
    user_id = client.portal.call(get_user_by_email, client.app.state.db, EMAIL)["id"]
    assert user_id

    client.portal.call(set_password, client.app.state.db, EMAIL, "a-brand-new-password")
    client.cookies.clear()

    old = client.post("/auth/login", data={"username": EMAIL, "password": PASSWORD})
    new = client.post("/auth/login", data={"username": EMAIL, "password": "a-brand-new-password"})

    assert (old.status_code, new.status_code) == (400, 204)
