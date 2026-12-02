"""Policy watcher: one check over all snapshots with a fake web and a fake model."""

import hashlib
from datetime import UTC, datetime

import httpx
import pytest
from policy_watch_helpers import policy_web, write_policies

from music_rights_agent.config import Settings
from music_rights_agent.policy_watch import runner
from music_rights_agent.policy_watch.assess import AssessmentError
from music_rights_agent.policy_watch.runner import run_policy_check
from music_rights_agent.schemas.policy_watch import ChangeAssessment, ChangeReview

RELEVANT = ChangeAssessment(
    relevant=True, topics=["ai_disclosure"], confidence="high",
    summary="The AI credit became optional.", reasoning="Creators no longer have to label.",
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)  # in the past: a finished check ends after it


class FakeAssessor:
    """Replaces the model call; records the files it was asked about."""

    def __init__(self, cost: float | None = 0.01, fail: bool = False) -> None:
        self.cost, self.fail, self.files = cost, fail, []

    async def __call__(self, snapshot, changes):
        self.files.append(snapshot.file)
        if self.fail:
            raise AssessmentError("the model call failed or timed out")
        return RELEVANT, self.cost


@pytest.fixture
def settings(tmp_path):
    write_policies(tmp_path / "policies")
    return Settings(_env_file=None, data_dir=tmp_path)


@pytest.fixture
def assessor(monkeypatch) -> FakeAssessor:
    fake = FakeAssessor()
    monkeypatch.setattr(runner, "assess_change", fake)
    return fake


def by_file(check) -> dict:
    return {s.file: s for s in check.snapshots}


async def run(settings, web=None, previous=None):
    web = web or policy_web()
    async with web.client() as client:
        return await run_policy_check(settings, client, previous), web


async def test_every_snapshot_gets_a_status_and_only_the_changed_one_reaches_the_model(
    settings, assessor,
) -> None:
    check, _ = await run(settings)

    found = by_file(check)
    assert {f: s.status for f, s in found.items()} == {
        "a_same.md": "unchanged", "b_changed.md": "changed", "c_gone.md": "error",
        "d_other.md": "not_comparable", "e_nourl.md": "error",
    }
    assert assessor.files == ["b_changed.md"]  # one call, for the one snapshot that changed
    assert check.summary.model_dump() == {
        "total": 5, "unchanged": 1, "changed": 1, "relevant": 1, "not_comparable": 1, "errors": 2,
    }
    assert check.cost_usd == pytest.approx(0.01) and check.disclaimer == "Not legal advice."


async def test_the_changed_snapshot_has_its_diff_and_the_assessment(settings, assessor) -> None:
    check, _ = await run(settings)

    changed = by_file(check)["b_changed.md"]
    assert changed.assessment == RELEVANT and not changed.assessment_reused
    assert changed.changes[0].kind == "changed" and "[-must-] {+may+}" in changed.changes[0].diff
    assert changed.source == "spotify" and changed.as_of == "2026-11-26"
    assert changed.url == "https://policy.example.com/b" and changed.diff_hash


async def test_failures_are_explained_per_snapshot_and_do_not_stop_the_others(
    settings, assessor,
) -> None:
    check, _ = await run(settings)

    found = by_file(check)
    assert found["c_gone.md"].note == "not checked: the server answered HTTP 404"
    assert found["e_nourl.md"].note == runner.NO_URL
    assert "JavaScript" in found["d_other.md"].note and found["d_other.md"].found_share == 0.0
    assert found["a_same.md"].found_share == 1.0 and found["a_same.md"].assessment is None


async def test_only_the_urls_of_the_snapshots_are_requested(settings, assessor) -> None:
    _, web = await run(settings)

    assert sorted(web.requested) == [
        "https://help.example.org/c", "https://policy.example.com/a",
        "https://policy.example.com/b", "https://policy.example.com/d",
    ]


async def test_a_redirect_to_a_host_that_is_no_snapshot_domain_is_an_error(
    settings, assessor,
) -> None:
    web = policy_web()
    web.routes["https://policy.example.com/a"] = httpx.Response(
        302, headers={"location": "https://evil.test/x"}
    )

    check, web = await run(settings, web)

    assert "evil.test is not a domain" in by_file(check)["a_same.md"].note
    assert "https://evil.test/x" not in web.requested


async def test_nothing_in_the_policies_folder_is_changed(settings, assessor) -> None:
    folder = settings.policies_dir

    def digest() -> dict:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*")}

    before = digest()
    await run(settings)

    assert digest() == before  # no snapshot written, nothing to re-ingest


async def test_the_same_difference_reuses_the_earlier_assessment(settings, assessor) -> None:
    first, _ = await run(settings)

    second, _ = await run(settings, previous=first)

    assert assessor.files == ["b_changed.md"]  # only the first check called the model
    again = by_file(second)["b_changed.md"]
    assert again.assessment == RELEVANT and again.assessment_reused
    assert second.cost_usd == 0.0 and second.summary.relevant == 1


async def test_the_same_difference_keeps_the_decision_of_a_person(settings, assessor) -> None:
    first, _ = await run(settings)
    decided = ChangeReview(decision="dismiss", note="only a date", decided_at=NOW)
    earlier = by_file(first)["b_changed.md"].model_copy(update={"review": decided})
    previous = first.model_copy(update={"snapshots": [earlier]})

    second, _ = await run(settings, previous=previous)

    assert by_file(second)["b_changed.md"].review == decided
    assert by_file(first)["b_changed.md"].review is None  # the model never sets a review


async def test_a_new_difference_does_not_get_the_old_decision(settings, assessor) -> None:
    first, _ = await run(settings)
    decided = ChangeReview(decision="accept", decided_at=NOW)
    earlier = by_file(first)["b_changed.md"].model_copy(
        update={"review": decided, "diff_hash": "other"}
    )
    previous = first.model_copy(update={"snapshots": [earlier]})

    second, _ = await run(settings, previous=previous)

    assert by_file(second)["b_changed.md"].review is None


async def test_an_id_and_start_time_that_are_passed_are_kept(settings, assessor) -> None:
    async with policy_web().client() as client:
        check = await run_policy_check(settings, client, check_id="fixed", created_at=NOW)

    assert check.check_id == "fixed" and check.created_at == NOW and check.status == "done"
    assert check.finished_at is not None and check.finished_at >= NOW


async def test_a_new_difference_is_assessed_again(settings, assessor) -> None:
    first, _ = await run(settings)
    earlier = by_file(first)["b_changed.md"].model_copy(update={"diff_hash": "other"})
    previous = first.model_copy(update={"snapshots": [earlier]})

    await run(settings, previous=previous)

    assert assessor.files == ["b_changed.md", "b_changed.md"]


async def test_a_failed_assessment_keeps_the_change_without_an_assessment(
    settings, monkeypatch,
) -> None:
    monkeypatch.setattr(runner, "assess_change", FakeAssessor(fail=True))

    check, _ = await run(settings)

    changed = by_file(check)["b_changed.md"]
    assert changed.status == "changed" and changed.assessment is None and changed.changes
    assert changed.note == "not assessed: the model call failed or timed out"
    assert check.summary.relevant == 0 and check.summary.changed == 1


async def test_a_check_without_a_reported_cost_has_no_cost(settings, monkeypatch) -> None:
    monkeypatch.setattr(runner, "assess_change", FakeAssessor(cost=None))

    check, _ = await run(settings)

    assert check.cost_usd is None


async def test_the_cost_limit_stops_further_model_calls(tmp_path, monkeypatch) -> None:
    write_policies(tmp_path / "policies")
    fake = FakeAssessor()
    monkeypatch.setattr(runner, "assess_change", fake)

    check, _ = await run(Settings(_env_file=None, data_dir=tmp_path, max_cost_usd=0.0))

    assert fake.files == [] and by_file(check)["b_changed.md"].note == runner.COST_CAP


async def test_an_unexpected_error_in_one_snapshot_is_contained(settings, monkeypatch) -> None:
    def broken(body: bytes, charset: str | None = None) -> str:
        raise ValueError("boom with internal details")

    monkeypatch.setattr(runner, "html_to_markdown", broken)

    check, _ = await run(settings)

    notes = [s.note for s in check.snapshots]
    assert notes.count("not checked: unexpected ValueError") == 3  # a, b and d reached the parser
    assert all("internal details" not in (note or "") for note in notes)
    assert check.summary.errors == 5  # the other two failed for their own reasons
