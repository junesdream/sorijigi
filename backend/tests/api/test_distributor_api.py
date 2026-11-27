"""POST /runs with the distributor field (fake checks, no LLM calls)."""

from conftest import VALID


def test_the_distributor_is_stored_and_returned_with_the_run(client) -> None:
    run_id = client.post("/runs", json={**VALID, "distributor": "amuse"}).json()["run_id"]

    assert client.get(f"/runs/{run_id}").json()["input"]["distributor"] == "amuse"


def test_a_run_without_the_field_gets_none(client) -> None:
    run_id = client.post("/runs", json=VALID).json()["run_id"]

    assert client.get(f"/runs/{run_id}").json()["input"]["distributor"] == "none"


def test_an_unknown_distributor_is_422_and_names_the_field(client) -> None:
    response = client.post("/runs", json={**VALID, "distributor": "believe"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "distributor"
