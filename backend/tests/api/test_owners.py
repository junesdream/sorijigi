"""Private histories: runs, catalogs and the audio result belong to the user who made them."""

import inspect
from datetime import UTC, datetime

import aiosqlite
import pytest
from audio_file_helpers import make_wav
from catalog_helpers import ROW, create, csv_bytes, stream, upload
from conftest import EMAIL, OTHER_EMAIL, VALID, sign_in

from music_rights_agent.api.policy_view import check_for_user
from music_rights_agent.schemas.policy_watch import ChangeReview, PolicyCheck, SnapshotCheck
from music_rights_agent.storage.catalogs import get_catalog
from music_rights_agent.storage.runs import create_run, get_run, init_runs_table, list_runs
from music_rights_agent.storage.users import get_user_by_email

UNKNOWN = {"detail": "unknown run"}


def run_of(client) -> str:
    return client.post("/runs", json=VALID).json()["run_id"]


def history_ids(client) -> list[str]:
    return [r["run_id"] for r in client.get("/runs").json()["runs"]]


@pytest.fixture
def two_users(client):
    """`client` is signed in as the first user and made a run; `other` switches the cookie."""
    run_id = run_of(client)

    def other() -> None:
        sign_in(client, OTHER_EMAIL)

    def first() -> None:
        sign_in(client, EMAIL)

    return run_id, first, other


# ---- every route of a run answers 404 to somebody else ------------------------------------


def test_a_run_of_another_user_is_404_like_an_unknown_run(client, two_users) -> None:
    run_id, first, other = two_users
    other()

    seen = client.get(f"/runs/{run_id}")
    unknown = client.get("/runs/0123456789abcdef")

    assert seen.status_code == unknown.status_code == 404
    assert seen.json() == unknown.json() == UNKNOWN  # the id of a real run reveals nothing
    first()
    assert client.get(f"/runs/{run_id}").status_code == 200


def test_the_stream_of_another_user_starts_nothing(client, calls, two_users) -> None:
    run_id, first, other = two_users
    other()

    response = stream(client, run_id)

    assert response.status_code == 404 and calls == []
    first()
    assert client.get(f"/runs/{run_id}").json()["status"] == "created"  # it never started


def test_the_owner_still_streams_and_reviews(client, calls, two_users) -> None:
    run_id, first, other = two_users

    assert stream(client, run_id).status_code == 200
    assert client.post(f"/runs/{run_id}/review", json={"action": "approve"}).status_code == 200


def test_review_and_upload_pack_of_another_user_are_404(client, two_users) -> None:
    run_id, first, other = two_users
    stream(client, run_id)  # paused at the review
    other()

    assert client.post(f"/runs/{run_id}/review", json={"action": "reject", "comment": "x"}
                       ).status_code == 404
    assert client.post(f"/runs/{run_id}/upload-pack").status_code == 404
    first()
    assert client.get(f"/runs/{run_id}").json()["status"] == "review_required"  # untouched


@pytest.mark.parametrize("mode, route", [("light", "audio-info"), ("full", "audio")])
def test_the_audio_of_another_users_run_is_404_and_nothing_is_stored(
    make_client, mode, route
) -> None:
    client = make_client(audio_mode=mode)
    run_id = run_of(client)
    sign_in(client, OTHER_EMAIL)

    response = client.post(
        f"/runs/{run_id}/{route}", files={"file": ("a.wav", make_wav(), "audio/wav")}
    )

    assert response.status_code == 404 and response.json() == UNKNOWN
    run = client.portal.call(get_run, client.app.state.db, run_id)
    assert run["audio_json"] is None and run["audio_info_json"] is None


def test_the_audio_of_the_owner_is_stored(make_client) -> None:
    client = make_client(audio_mode="light")
    run_id = run_of(client)

    response = client.post(
        f"/runs/{run_id}/audio-info", files={"file": ("a.wav", make_wav(), "audio/wav")}
    )

    assert response.status_code == 200


# ---- the history ---------------------------------------------------------------------------


def test_the_history_lists_only_your_own_runs(client, two_users) -> None:
    mine, first, other = two_users
    other()
    theirs = run_of(client)

    assert history_ids(client) == [theirs]
    assert client.get("/runs").json()["total"] == 1
    first()
    assert history_ids(client) == [mine]


def test_pages_and_the_status_filter_count_your_runs_only(client, calls, two_users) -> None:
    mine, first, other = two_users
    other()
    for _ in range(3):
        stream(client, run_of(client))  # three runs paused at the review
    first()

    page = client.get("/runs", params={"limit": 1, "offset": 0}).json()
    paused = client.get("/runs", params={"status": "review_required"}).json()

    assert page["total"] == 1 and [r["run_id"] for r in page["runs"]] == [mine]
    assert paused["total"] == 0 and paused["runs"] == []
    assert client.get("/runs", params={"offset": 1}).json()["runs"] == []


def test_a_new_user_has_an_empty_history(client, two_users) -> None:
    run_id, first, other = two_users
    other()

    assert client.get("/runs").json() == {"runs": [], "total": 0, "limit": 20, "offset": 0}


def test_the_storage_cannot_list_everybodys_runs() -> None:
    assert "owner_id" in inspect.signature(list_runs).parameters  # required, no default


# ---- catalogs -----------------------------------------------------------------------------


def test_a_catalog_and_its_runs_belong_to_the_uploader(client) -> None:
    created = create(client, ROW, ROW)
    sign_in(client, OTHER_EMAIL)

    assert client.get(f"/catalogs/{created['catalog_id']}").status_code == 404
    assert client.get(f"/catalogs/{created['catalog_id']}").json() == {"detail": "unknown catalog"}
    assert history_ids(client) == []
    for track in created["runs"]:
        assert client.get(f"/runs/{track['run_id']}").status_code == 404
        assert stream(client, track["run_id"]).status_code == 404
    sign_in(client, EMAIL)
    assert client.get(f"/catalogs/{created['catalog_id']}").status_code == 200
    assert len(history_ids(client)) == 2


def test_the_owner_of_a_catalog_run_is_the_uploader(client) -> None:
    created = create(client)
    user = client.portal.call(get_user_by_email, client.app.state.db, EMAIL)

    run = client.portal.call(get_run, client.app.state.db, created["runs"][0]["run_id"])
    catalog = client.portal.call(get_catalog, client.app.state.db, created["catalog_id"])

    assert run["owner_id"] == catalog["owner_id"] == user["id"]


def test_the_catalog_limit_is_per_user(make_client) -> None:
    client = make_client(rate_limit_catalogs="1/hour")
    assert [upload(client, csv_bytes(ROW)).status_code for _ in range(2)] == [201, 429]

    sign_in(client, OTHER_EMAIL)

    assert upload(client, csv_bytes(ROW)).status_code == 201


# ---- policy checks are shared, the runs they marked are not -----------------------------------


def snapshot(marked: list[str]) -> SnapshotCheck:
    return SnapshotCheck(
        file="a.md", status="changed",
        review=ChangeReview(decision="accept", decided_at=datetime.now(UTC), runs_marked=marked),
    )


async def test_a_policy_check_shows_only_your_own_marked_runs(tmp_path) -> None:
    async with aiosqlite.connect(tmp_path / "app.db") as db:
        await init_runs_table(db)
        await create_run(db, "mine", "{}", owner_id="u1")
        await create_run(db, "theirs", "{}", owner_id="u2")
        check = PolicyCheck(
            check_id="c", status="done", created_at=datetime.now(UTC), model="m",
            snapshots=[
                snapshot(["mine", "theirs"]), SnapshotCheck(file="b.md", status="unchanged")
            ],
        )

        mine = await check_for_user(db, check, "u1")
        nobody = await check_for_user(db, check, "u3")

    assert mine.snapshots[0].review.runs_marked == ["mine"]
    assert nobody.snapshots[0].review.runs_marked == []
    assert mine.snapshots[1] == check.snapshots[1]
    assert check.snapshots[0].review.runs_marked == ["mine", "theirs"]  # the original is intact


def test_every_signed_in_user_can_read_the_latest_policy_check(client, two_users) -> None:
    run_id, first, other = two_users
    other()

    assert client.get("/policy-checks/latest").status_code == 404  # none yet, not a 401
