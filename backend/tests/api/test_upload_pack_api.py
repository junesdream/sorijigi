"""POST /runs/{id}/upload-pack: gating, cache, errors and cost. The pack builder is a fake."""

from datetime import UTC, datetime

import pytest
from conftest import VALID

from music_rights_agent.api import upload_pack as service
from music_rights_agent.schemas.upload_pack import UploadPack
from music_rights_agent.storage.upload_packs import get_pack_json, save_pack_json
from music_rights_agent.upload_pack.generate import UploadPackError


def make_pack(run_id: str, cost_usd: float | None = None) -> UploadPack:
    return UploadPack(
        run_id=run_id, generated_at=datetime.now(UTC), model="m/agent", cost_usd=cost_usd,
        markdown="# Upload pack\n",
    )


@pytest.fixture
def builds(monkeypatch) -> list[str]:
    """Replaces the model call; the list records the run ids it was called for."""
    ran: list[str] = []

    async def build(run_id, report):
        ran.append(run_id)
        return make_pack(run_id, cost_usd=0.02)

    monkeypatch.setattr(service, "build_upload_pack", build)
    return ran


def paused_run(client) -> str:
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")
    return run_id


def reviewed_run(client, body=None) -> str:
    run_id = paused_run(client)
    client.post(f"/runs/{run_id}/review", json=body or {"action": "approve"})
    return run_id


def pack_of(client, run_id):
    return client.post(f"/runs/{run_id}/upload-pack")


def stored_cost(client, run_id) -> float:
    async def read() -> float:
        async with client.app.state.db.execute(
            "SELECT total_cost_usd FROM runs WHERE run_id = ?", (run_id,)
        ) as cursor:
            return (await cursor.fetchone())[0]

    return client.portal.call(read)


def test_an_approved_run_gets_its_pack(client, builds) -> None:
    run_id = reviewed_run(client)

    response = pack_of(client, run_id)

    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == run_id and body["markdown"] == "# Upload pack\n"
    assert body["disclaimer"] == "Not legal advice."
    assert builds == [run_id]
    assert client.app.state.pack_active == set()


def test_an_edited_report_counts_as_approved(client, builds) -> None:
    edit = {"action": "edit", "comment": "c",
            "overrides": [{"platform": "spotify", "verdict": "allowed", "note": "checked"}]}
    run_id = reviewed_run(client, edit)

    assert pack_of(client, run_id).status_code == 200


def test_the_pack_is_cached_and_the_model_runs_once(client, builds) -> None:
    run_id = reviewed_run(client)

    first = pack_of(client, run_id).json()
    second = pack_of(client, run_id).json()

    assert second == first
    assert builds == [run_id]
    assert client.portal.call(get_pack_json, client.app.state.db, run_id) is not None


def test_the_cost_is_added_to_the_run_so_the_budgets_count_it(client, builds) -> None:
    run_id = reviewed_run(client)
    before = stored_cost(client, run_id)

    pack_of(client, run_id)
    pack_of(client, run_id)  # cached: no second cost

    assert stored_cost(client, run_id) == pytest.approx(before + 0.02)


def test_a_run_that_waits_for_the_review_has_no_pack(client, builds) -> None:
    run_id = paused_run(client)

    response = pack_of(client, run_id)

    assert response.status_code == 409 and "finished" in response.json()["detail"]
    assert builds == []


def test_a_run_that_was_not_started_has_no_pack(client, builds) -> None:
    run_id = client.post("/runs", json=VALID).json()["run_id"]

    assert pack_of(client, run_id).status_code == 409
    assert builds == []


def test_a_rejected_report_has_no_pack(client, builds) -> None:
    run_id = reviewed_run(client, {"action": "reject", "comment": "sources outdated"})

    response = pack_of(client, run_id)

    assert response.status_code == 409 and "approved" in response.json()["detail"]
    assert builds == []


def test_an_unknown_run_is_404(client, builds) -> None:
    assert pack_of(client, "nope").status_code == 404


def test_a_pack_that_is_being_generated_is_409_and_the_claim_stays(client, builds) -> None:
    run_id = reviewed_run(client)
    client.app.state.pack_active.add(run_id)  # another request is generating it

    assert pack_of(client, run_id).status_code == 409
    assert client.app.state.pack_active == {run_id}
    assert builds == []


def test_a_failed_model_call_is_502_nothing_is_stored_and_a_retry_works(
    client, monkeypatch, builds
) -> None:
    run_id = reviewed_run(client)
    real_build = service.build_upload_pack
    failures = [UploadPackError("the model call failed or timed out")]

    async def flaky(run_id, report):
        if failures:
            raise failures.pop()
        return await real_build(run_id, report)

    monkeypatch.setattr(service, "build_upload_pack", flaky)

    failed = pack_of(client, run_id)

    assert failed.status_code == 502
    assert "could not be generated" in failed.json()["detail"]
    assert client.portal.call(get_pack_json, client.app.state.db, run_id) is None
    assert client.app.state.pack_active == set()
    assert pack_of(client, run_id).status_code == 200  # nothing was cached: it runs again


def test_the_daily_budget_stops_a_new_pack(make_client, builds) -> None:
    client = make_client(daily_budget_usd=0.01)  # the fake run's checks cost 0.03
    run_id = reviewed_run(client)

    response = pack_of(client, run_id)

    assert response.status_code == 429
    assert builds == [] and client.app.state.pack_active == set()


def test_a_pack_that_cannot_be_read_any_more_is_generated_again(client, builds) -> None:
    run_id = reviewed_run(client)
    pack_of(client, run_id)
    client.portal.call(save_pack_json, client.app.state.db, run_id, '{"run_id": "old"}')

    assert pack_of(client, run_id).status_code == 200
    assert builds == [run_id, run_id]


def test_reopening_the_stream_of_a_done_run_keeps_the_pack_cost(client, builds) -> None:
    run_id = reviewed_run(client)
    pack_of(client, run_id)
    with_pack = stored_cost(client, run_id)

    response = client.get(f"/runs/{run_id}/stream")  # done: only the done event, cost rewritten

    assert "event: done" in response.text
    assert stored_cost(client, run_id) == pytest.approx(with_pack)


def test_the_pack_still_counts_for_the_budget_after_the_stream_is_reopened(
    make_client, builds
) -> None:
    client = make_client(user_daily_budget_usd=0.04)  # checks 0.03 + pack 0.02 = 0.05
    run_id = reviewed_run(client)
    pack_of(client, run_id)
    client.get(f"/runs/{run_id}/stream")

    response = client.post("/runs", json=VALID)

    assert response.status_code == 429 and "Your daily budget" in response.json()["detail"]
