"""Helpers of the policy check API tests: start a check, poll it until it ends."""

import asyncio
import time


def settle(client) -> None:
    """Waits until the background tasks of the checks are over (the running flag is cleared)."""
    async def drain() -> None:
        await asyncio.gather(*client.app.state.policy_tasks)

    client.portal.call(drain)


def wait_for(client, check_id: str, timeout_s: float = 10.0) -> dict:
    """Polls GET /policy-checks/{id} until the status is not `running`."""
    deadline = time.monotonic() + timeout_s
    while True:
        body = client.get(f"/policy-checks/{check_id}").json()
        if body["status"] != "running" or time.monotonic() > deadline:
            settle(client)
            return body
        time.sleep(0.02)


def run_check(client) -> dict:
    """Starts a check, waits for the end, returns the finished check."""
    response = client.post("/policy-checks")
    assert response.status_code == 202, response.text
    return wait_for(client, response.json()["check_id"])
