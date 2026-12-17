"""evals/e2e_artifacts.py: the search log of an end-to-end run, and the held-out guard."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from e2e_artifacts import resolve_cases_dir, write_artifacts
from reporting import CaseResult

from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.experiment import SearchLog
from music_rights_agent.schemas.retrieval import SearchTrace

CASES_DIR = Path(__file__).resolve().parents[1] / "evals" / "cases"


def test_the_search_log_names_the_check_of_every_search(tmp_path) -> None:
    case = EvalCase.model_validate_json((CASES_DIR / "ai_persona_multi.json").read_text())
    result = CaseResult(case, 1.0, run=1)
    result.traces = [
        SearchTrace(query="a", sources=["suno"], chunking="section", depth=4, k_final=4),
        SearchTrace(query="b", sources=["spotify"], chunking="section", depth=4, k_final=4),
    ]
    log = tmp_path / "log.json"

    manifest = write_artifacts(
        [result], started=datetime.now(UTC), total_seconds=1.0, runs=2, concurrency=3,
        cases_dir=CASES_DIR, frozen=False, output=None, search_log=log, note=None)

    assert manifest is None  # no result file, so no manifest beside it
    entries = SearchLog.model_validate_json(log.read_text()).searches
    assert [(e.case_id, e.run, e.check) for e in entries] == [
        ("ai_persona_multi", 2, "license"), ("ai_persona_multi", 2, "spotify")]


def test_the_default_cases_need_no_freeze() -> None:
    assert resolve_cases_dir(None, CASES_DIR) == (CASES_DIR, False)


def test_the_held_out_cases_are_refused_until_they_are_frozen(tmp_path, monkeypatch) -> None:
    import e2e_artifacts

    held = tmp_path / "cases_heldout"
    held.mkdir()

    def refuse(names: list[str]) -> dict[str, str]:
        raise SystemExit("not frozen")

    monkeypatch.setitem(e2e_artifacts.HELDOUT_PATHS, "h-e2e", held)
    monkeypatch.setattr(e2e_artifacts, "require_frozen", refuse)

    with pytest.raises(SystemExit, match="not frozen"):
        resolve_cases_dir(held, CASES_DIR)
