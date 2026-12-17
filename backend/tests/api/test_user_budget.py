"""The daily budget per user and for the whole service."""

from catalog_helpers import ROW, csv_bytes, stored, stream, upload
from conftest import OTHER_EMAIL, VALID, sign_in

from music_rights_agent.config import Settings


def run_of(client) -> str:
    return client.post("/runs", json=VALID).json()["run_id"]


def test_the_user_budget_stops_one_user_and_not_the_other(make_client, calls) -> None:
    client = make_client(user_daily_budget_usd=0.02)  # one fake run costs 0.03
    stream(client, run_of(client))

    mine = client.post("/runs", json=VALID)
    sign_in(client, OTHER_EMAIL)
    theirs = client.post("/runs", json=VALID)

    assert mine.status_code == 429
    assert mine.json()["detail"].startswith("Your daily budget of $0.02 is used up ($0.03 spent")
    assert theirs.status_code == 201


def test_the_budget_of_one_user_does_not_count_the_runs_of_another(make_client, calls) -> None:
    client = make_client(user_daily_budget_usd=0.05)
    stream(client, run_of(client))  # 0.03 of the first user's 0.05
    sign_in(client, OTHER_EMAIL)
    stream(client, run_of(client))  # 0.03 of the second user's 0.05

    assert client.post("/runs", json=VALID).status_code == 201  # 0.03 < 0.05 for each of them


def test_the_service_budget_counts_everybody(make_client, calls) -> None:
    client = make_client(daily_budget_usd=0.05)
    stream(client, run_of(client))
    sign_in(client, OTHER_EMAIL)
    stream(client, run_of(client))  # together 0.06

    response = client.post("/runs", json=VALID)

    assert response.status_code == 429 and response.json()["detail"].startswith("Daily budget")


def test_the_user_budget_stops_a_catalog_too(make_client, calls) -> None:
    client = make_client(user_daily_budget_usd=0.02)
    stream(client, run_of(client))

    response = upload(client, csv_bytes(ROW))

    assert response.status_code == 429 and "Your daily budget" in response.json()["detail"]
    assert stored(client, "catalogs") == 0


def test_the_default_shares_of_the_budget() -> None:
    settings = Settings(_env_file=None)

    assert settings.user_daily_budget_usd == 0.5 and settings.daily_budget_usd == 2.0
    assert settings.user_daily_budget_usd < settings.daily_budget_usd


def test_the_upload_pack_counts_for_the_owner_of_the_run(make_client, calls) -> None:
    client = make_client(user_daily_budget_usd=0.02)
    run_id = run_of(client)
    stream(client, run_id)  # the run's checks cost 0.03
    client.post(f"/runs/{run_id}/review", json={"action": "approve"})

    response = client.post(f"/runs/{run_id}/upload-pack")

    assert response.status_code == 429 and "Your daily budget" in response.json()["detail"]
