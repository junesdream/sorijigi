"""POST /policy-checks/{id}/review: accept marks the runs that cite the file, dismiss does not.

The runs are real (fake checks, real graph and review) and cite a snapshot file through the
evidence of their report; the web and the model of the policy check are fakes (conftest.py).
"""

import hashlib

import pytest
from conftest import VALID
from policy_check_helpers import run_check, settle, wait_for
from policy_watch_helpers import CHANGED as CHANGED_PAGE
from policy_watch_helpers import html, page_html

from music_rights_agent.api import policy_check_run
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.schemas.report import Citation, Finding
from music_rights_agent.schemas.usage import NodeUsage

CHANGED = "b_changed.md"  # the snapshot of the fixture check that has a relevant change
ACCEPT = {"decisions": [{"file": CHANGED, "decision": "accept"}]}


@pytest.fixture
def cites(monkeypatch, calls) -> dict:
    """Makes the fake checks cite a snapshot file: set cites["file"] before a run is created
    (None = no citation). The evidence of the report comes from the chunk metadata."""
    cited: dict = {"file": CHANGED}

    async def run_check(check, sources, track):
        node = "license_check" if check == "license" else str(check)
        citations = [Citation(chunk_id="c1", file="x.md", url="https://x.test", quote="q")]
        finding = Finding(
            check=check, verdict="unclear", reasoning="fake", monetization="unclear",
            monetization_note="fake", citations=citations if cited["file"] else [],
        )
        usage = NodeUsage(node=node, tokens_in=2, tokens_out=3, cost_usd=0.01, duration_s=0.1)
        return {"findings": [finding], "usage": [usage], "total_cost_usd": 0.01}

    def chunk_metadata(ids):
        meta = {"source": "spotify", "file": cited["file"], "url": "https://p.test", "as_of": "d"}
        return {chunk_id: meta for chunk_id in ids} if cited["file"] else {}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)
    monkeypatch.setattr(report_node, "get_chunk_metadata", chunk_metadata)
    return cited


def paused_run(client) -> str:
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")
    return run_id


def reviewed_run(client, body=None) -> str:
    run_id = paused_run(client)
    client.post(f"/runs/{run_id}/review", json=body or {"action": "approve"})
    return run_id


def review(client, check_id: str, body=None):
    # `is None`, not `or`: an empty body ({}) must reach the API as it is
    return client.post(f"/policy-checks/{check_id}/review", json=ACCEPT if body is None else body)


def review_of(body: dict, file: str = CHANGED) -> dict | None:
    return next(s for s in body["snapshots"] if s["file"] == file)["review"]


def digest(folder) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*")}


def test_accepting_marks_the_runs_whose_approved_report_cites_the_file(
    watcher, cites,
) -> None:
    client = watcher()
    run_id = reviewed_run(client)
    check = run_check(client)

    response = review(client, check["check_id"], {"decisions": [
        {"file": CHANGED, "decision": "accept", "note": "Read the page."}
    ]})

    assert response.status_code == 200
    decided = review_of(response.json())
    assert decided["decision"] == "accept" and decided["note"] == "Read the page."
    assert decided["runs_marked"] == [run_id] and decided["decided_at"]
    view = client.get(f"/runs/{run_id}").json()
    assert view["needs_recheck"] is True
    [reason] = view["recheck_reasons"]
    assert reason["file"] == CHANGED and reason["source"] == "spotify"
    assert reason["title"] == "Example policy"
    assert reason["check_id"] == check["check_id"]
    assert reason["summary"] == "The payout threshold changed." and reason["marked_at"]
    assert view["report"]["status"] == "approved"  # the report itself is not touched


def test_an_edited_report_counts_like_an_approved_one(watcher, cites) -> None:
    client = watcher()
    edit = {"action": "edit", "comment": "c",
            "overrides": [{"platform": "spotify", "verdict": "allowed", "note": "checked"}]}
    run_id = reviewed_run(client, edit)
    check = run_check(client)

    review(client, check["check_id"])

    assert client.get(f"/runs/{run_id}").json()["needs_recheck"] is True


def test_only_finished_approved_runs_that_cite_the_file_are_marked(watcher, cites) -> None:
    client = watcher(rate_limit_runs="100/hour")  # the test creates 6 runs (default 5/hour)
    cited = reviewed_run(client)
    paused = paused_run(client)  # a draft: it waits for a person, there is nothing to recheck
    rejected = reviewed_run(client, {"action": "reject", "comment": "wrong"})
    created = client.post("/runs", json=VALID).json()["run_id"]  # not started
    cites["file"] = "a_same.md"
    other_file = reviewed_run(client)  # cites another policy file
    cites["file"] = None
    no_evidence = reviewed_run(client)
    check = run_check(client)

    body = review(client, check["check_id"]).json()

    assert review_of(body)["runs_marked"] == [cited]
    marked = {rid: client.get(f"/runs/{rid}").json()["needs_recheck"]
              for rid in (cited, paused, rejected, created, other_file, no_evidence)}
    assert marked == {cited: True, paused: False, rejected: False, created: False,
                      other_file: False, no_evidence: False}


def test_dismissing_marks_nothing_but_is_recorded(watcher, cites) -> None:
    client = watcher()
    run_id = reviewed_run(client)
    check = run_check(client)

    body = review(client, check["check_id"], {"decisions": [
        {"file": CHANGED, "decision": "dismiss", "note": "only a date"}
    ]}).json()

    assert review_of(body)["decision"] == "dismiss" and review_of(body)["runs_marked"] == []
    view = client.get(f"/runs/{run_id}").json()
    assert view["needs_recheck"] is False and view["recheck_reasons"] == []


def test_the_decision_is_stored_with_the_check(watcher, cites) -> None:
    client = watcher()
    check = run_check(client)

    review(client, check["check_id"])

    stored = client.get(f"/policy-checks/{check['check_id']}").json()
    assert review_of(stored)["decision"] == "accept"
    assert client.get("/policy-checks/latest").json() == stored


def test_a_review_changes_no_snapshot(watcher, cites) -> None:
    client = watcher()
    reviewed_run(client)
    folder = client.app.state.settings.policies_dir
    check = run_check(client)
    before = digest(folder)

    review(client, check["check_id"])

    assert digest(folder) == before  # no snapshot edit, nothing to re-ingest


def test_a_plain_run_does_not_need_a_recheck(client) -> None:
    run_id = client.post("/runs", json=VALID).json()["run_id"]

    view = client.get(f"/runs/{run_id}").json()

    assert view["needs_recheck"] is False and view["recheck_reasons"] == []


def test_a_file_that_is_not_a_relevant_change_is_422_and_nothing_is_applied(
    watcher, cites,
) -> None:
    client = watcher()
    run_id = reviewed_run(client)
    check = run_check(client)

    for file in ("a_same.md", "c_gone.md", "nope.md"):  # unchanged, error, unknown
        body = {"decisions": [{"file": CHANGED, "decision": "accept"},
                              {"file": file, "decision": "accept"}]}
        response = review(client, check["check_id"], body)

        assert response.status_code == 422, file
        assert response.json() == {"detail": f"{file} is not a relevant change of this check"}
    stored = client.get(f"/policy-checks/{check['check_id']}").json()
    assert review_of(stored) is None  # the valid decision of each request was not applied
    assert client.get(f"/runs/{run_id}").json()["needs_recheck"] is False


@pytest.mark.parametrize("body", [
    {},
    {"decisions": []},
    {"decisions": [{"file": CHANGED, "decision": "maybe"}]},
    {"decisions": [{"file": CHANGED, "decision": "accept", "extra": 1}]},
    {"decisions": [{"file": CHANGED, "decision": "accept"}] * 2},  # one decision per file
    {"decisions": [{"file": CHANGED, "decision": "accept", "note": "x" * 501}]},
])
def test_an_invalid_body_is_422(watcher, body) -> None:
    client = watcher()
    check = run_check(client)

    assert review(client, check["check_id"], body).status_code == 422


def test_a_change_can_only_be_reviewed_once(watcher, cites) -> None:
    client = watcher()
    run_id = reviewed_run(client)
    check = run_check(client)
    assert review(client, check["check_id"]).status_code == 200

    again = review(client, check["check_id"], {"decisions": [
        {"file": CHANGED, "decision": "dismiss"}
    ]})

    assert again.status_code == 409
    assert again.json() == {"detail": f"{CHANGED} was already reviewed"}
    stored = client.get(f"/policy-checks/{check['check_id']}").json()
    assert review_of(stored)["decision"] == "accept"  # the first decision stays
    assert client.get(f"/runs/{run_id}").json()["needs_recheck"] is True


def test_a_check_that_is_still_running_cannot_be_reviewed(watcher, gate, cites) -> None:
    client = watcher()
    gate.clear()
    started = client.post("/policy-checks").json()

    response = review(client, started["check_id"])

    assert response.status_code == 409
    assert response.json() == {"detail": "the policy check is not finished"}
    gate.set()
    wait_for(client, started["check_id"])


def test_a_failed_check_cannot_be_reviewed(watcher, monkeypatch) -> None:
    async def crash(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(policy_check_run, "run_policy_check", crash)
    client = watcher()
    failed = run_check(client)

    response = review(client, failed["check_id"])

    assert failed["status"] == "error" and response.status_code == 409
    settle(client)


def test_an_unknown_check_is_404(watcher) -> None:
    response = review(watcher(), "nope")

    assert response.status_code == 404 and response.json() == {"detail": "unknown policy check"}


def test_a_later_check_with_the_same_difference_keeps_the_decision(watcher, cites) -> None:
    client = watcher()
    reviewed_run(client)
    first = run_check(client)
    decided = review_of(review(client, first["check_id"]).json())

    second = run_check(client)  # the same page: the same differences, assessment reused

    assert review_of(second) == decided
    assert review(client, second["check_id"]).status_code == 409  # nothing left to decide


def test_several_changes_are_decided_in_one_request(watcher, cites, web) -> None:
    web.routes["https://policy.example.com/a"] = html(page_html(CHANGED_PAGE))  # a changes too
    client = watcher()
    run_id = reviewed_run(client)  # cites b_changed.md
    cites["file"] = "a_same.md"
    other_run = reviewed_run(client)  # cites a_same.md
    check = run_check(client)

    body = review(client, check["check_id"], {"decisions": [
        {"file": CHANGED, "decision": "accept"}, {"file": "a_same.md", "decision": "dismiss"},
    ]}).json()

    assert review_of(body)["runs_marked"] == [run_id]
    assert review_of(body, "a_same.md")["decision"] == "dismiss"
    assert client.get(f"/runs/{run_id}").json()["needs_recheck"] is True
    assert client.get(f"/runs/{other_run}").json()["needs_recheck"] is False
