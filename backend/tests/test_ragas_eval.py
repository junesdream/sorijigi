"""evals/ragas_eval.py: the samples and the averages. RAGAS itself is not imported here."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from ragas_eval import (
    METRICS,
    anthropic_finished,
    averages,
    build_samples,
    judge_info,
    missing_scores,
    ragas_judge,
    reference_for,
    render_finding,
    write_run,
)

from music_rights_agent.config import Settings
from music_rights_agent.schemas.eval import EvalCase, EvalOutput, FindingRecord
from music_rights_agent.schemas.experiment import CheckSearch, RunManifest, SearchLog
from music_rights_agent.schemas.report import Citation, Finding, Verdict
from music_rights_agent.schemas.retrieval import Hit, SearchTrace

CASES_DIR = Path(__file__).resolve().parents[1] / "evals" / "cases"
BASE = EvalCase.model_validate_json((CASES_DIR / "ai_persona_multi.json").read_text())


def finding(check: str = "spotify") -> Finding:
    cite = Citation(chunk_id="spotify::1", file="spotify.md", url="https://x.test",
                    quote="a quote with enough words in it")
    return Finding(check=check, verdict=Verdict.ALLOWED_WITH_CONDITIONS,
                   required_actions=["Tag the track"], reasoning="Because of the rule.",
                   monetization="conditional", monetization_note="Needs a tag.",
                   monetization_conditions=["Keep the tag"], citations=[cite])


def record(case_id: str = "ai_persona_multi", run: int = 1, check: str = "spotify",
           error: str | None = None) -> FindingRecord:
    return FindingRecord(case_id=case_id, run=run, check=check, finding=finding(check),
                         error=error)


def search(check_sources: list[str], ids: list[str], run: int = 1) -> CheckSearch:
    hits = [Hit(chunk_id=i, file="spotify.md", section="S", source="spotify", score=0.5,
                vector_score=0.5, chars=10) for i in ids]
    trace = SearchTrace(query="q", sources=check_sources, chunking="section", depth=4,
                        k_final=4, hits=hits)
    return CheckSearch(case_id="ai_persona_multi", run=run, check="spotify", trace=trace)


def output(*records: FindingRecord) -> EvalOutput:
    return EvalOutput(model="m", cases={r.case_id: BASE.input for r in records},
                      findings=list(records))


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "RAGAS_JUDGE_MODEL", "AGENT_PROVIDER"):
        monkeypatch.delenv(name, raising=False)


TEXTS = {"spotify::1": "chunk one", "spotify::2": "chunk two"}


def lookup(ids: list[str]) -> dict[str, str]:
    return {i: TEXTS[i] for i in ids if i in TEXTS}


def test_the_response_is_the_whole_finding() -> None:
    text = render_finding(finding())

    for part in ("allowed_with_conditions", "Because of the rule.", "Tag the track",
                 "Keep the tag", "a quote with enough words in it", "spotify.md"):
        assert part in text


def test_the_reference_is_the_label() -> None:
    text = reference_for(BASE, record())

    assert text is not None
    assert "Verdict: allowed." in text and "Monetization: allowed." in text
    assert BASE.expected["spotify"].key_action in text


def test_a_check_without_a_label_has_no_reference() -> None:
    assert reference_for(BASE, record(check="deezer")) is None


def test_an_excluded_monetization_label_is_left_out_of_the_reference() -> None:
    row = (BASE.id, "spotify")
    full = reference_for(BASE, record())
    cut = reference_for(BASE, record(), frozenset({(*row, "monetization")}))

    assert "Monetization:" in full and "Monetization:" not in cut
    assert cut.startswith("Verdict:") and cut.endswith(full.split("Key action:")[1])


def test_an_excluded_verdict_label_leaves_no_reference_and_no_sample() -> None:
    skip = frozenset({(BASE.id, "spotify", "verdict")})
    log = SearchLog(variant="base", chunking="section",
                    searches=[search(["spotify"], ["spotify::1"])])

    assert reference_for(BASE, record(), skip) is None
    samples, skipped = build_samples(output(record()), {BASE.id: BASE}, log, lookup,
                                     exclusions=skip)
    assert samples == [] and skipped["no_label"] == 1


def test_samples_use_the_chunks_of_the_logged_searches_without_duplicates() -> None:
    log = SearchLog(variant="base", chunking="section", searches=[
        search(["spotify"], ["spotify::1", "spotify::2"]), search(["spotify"], ["spotify::2"])])

    samples, skipped = build_samples(output(record()), {BASE.id: BASE}, log, lookup)

    assert len(samples) == 1 and sum(skipped.values()) == 0
    sample = samples[0]
    assert sample["retrieved_contexts"] == ["chunk one", "chunk two"]
    assert "Check: spotify" in sample["user_input"]
    assert sample["response"].startswith("Verdict:") and sample["reference"].startswith("Verdict")


def test_samples_leave_out_what_cannot_be_judged_and_say_why() -> None:
    log = SearchLog(variant="base", chunking="section",
                    searches=[search(["spotify"], ["spotify::1"])])
    findings = output(record(error="timeout"), record(check="deezer"),
                      record(run=2))  # run 2 has no search

    samples, skipped = build_samples(findings, {BASE.id: BASE}, log, lookup)

    assert samples == []
    assert skipped == {"stopped_or_error": 1, "no_label": 1, "no_chunks": 1}


def test_a_check_without_any_logged_search_does_not_ask_for_chunks() -> None:
    def refuse_empty(ids: list[str]) -> dict[str, str]:
        assert ids, "an empty id list must not reach the store"
        return {}

    log = SearchLog(variant="base", chunking="section", searches=[])

    samples, skipped = build_samples(output(record()), {BASE.id: BASE}, log, refuse_empty)

    assert samples == [] and skipped["no_chunks"] == 1


def test_the_limit_takes_the_first_samples_in_a_fixed_order() -> None:
    log = SearchLog(variant="base", chunking="section", searches=[
        search(["spotify"], ["spotify::1"], run=1), search(["spotify"], ["spotify::1"], run=2)])

    samples, _ = build_samples(output(record(run=2), record(run=1)), {BASE.id: BASE}, log,
                               lookup, limit=1)

    assert [s["run"] for s in samples] == [1]


def test_averages_skip_missing_and_nan_values() -> None:
    rows = [{"context_precision": 1.0, "context_recall": 0.5, "faithfulness": float("nan")},
            {"context_precision": 0.0, "context_recall": None, "faithfulness": None}]

    assert averages(rows) == {"context_precision": 0.5, "context_recall": 0.5,
                              "faithfulness": None}


# --- the judge: Anthropic directly, counted apart from OpenRouter ----------------------------


def test_the_judge_is_haiku_on_the_anthropic_api_by_default() -> None:
    info = judge_info(5, 12, (1000, 200))

    assert (info.provider, info.model) == ("anthropic", "claude-haiku-5-5")
    assert info.metrics == list(METRICS) and info.samples == 5
    assert (info.calls, info.tokens_in, info.tokens_out) == (12, 1000, 200)


def test_no_cost_is_invented_without_prices() -> None:
    info = judge_info(5, 12, (1000, 200))

    assert info.cost_usd is None
    assert info.price_per_mtok_in is None
    assert "estimated" in info.cost_note


def test_a_cost_exists_only_from_the_prices_given_and_says_so() -> None:
    info = judge_info(5, 12, (2_000_000, 500_000), prices=(1.0, 5.0))

    assert info.cost_usd == pytest.approx(2.0 + 2.5)
    assert (info.price_per_mtok_in, info.price_per_mtok_out) == (1.0, 5.0)
    assert "given on the command line" in info.cost_note


def test_calls_that_were_not_seen_stay_unmeasured() -> None:
    info = judge_info(5, None, None, prices=(1.0, 5.0))

    assert (info.calls, info.tokens_in, info.cost_usd) == (None, None, None)


def test_the_placeholder_key_counts_as_no_key() -> None:
    assert not Settings(_env_file=None).has_anthropic_key
    assert not Settings(_env_file=None, anthropic_api_key="sk-ant-your-key-here").has_anthropic_key
    assert Settings(_env_file=None, anthropic_api_key="sk-ant-real").has_anthropic_key
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        Settings(_env_file=None).require_anthropic_key()


def test_the_example_env_file_carries_the_placeholder_and_the_judge_setting() -> None:
    text = (Path(__file__).resolve().parents[1] / ".env.example").read_text()

    assert "ANTHROPIC_API_KEY=sk-ant-your-key-here" in text
    assert "RAGAS_JUDGE_MODEL=claude-haiku-5-5" in text


def test_the_judge_client_is_anthropic_and_needs_a_real_key(monkeypatch) -> None:
    from langchain_anthropic import ChatAnthropic
    from langchain_core.messages import HumanMessage

    from music_rights_agent import llm

    llm.get_ragas_judge_llm.cache_clear()
    monkeypatch.setattr(llm, "get_settings", lambda: Settings(_env_file=None))
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        llm.get_ragas_judge_llm()

    settings = Settings(_env_file=None, anthropic_api_key="a-key")  # the agent stays openrouter
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    client = llm.get_ragas_judge_llm()
    llm.get_ragas_judge_llm.cache_clear()

    assert isinstance(client, ChatAnthropic) and client.model == "claude-haiku-5-5"
    assert client.temperature is None  # the API rejects `temperature` for this model
    payload = client._get_request_payload([HumanMessage("hi")])
    assert "temperature" not in payload


def test_ragas_does_not_set_a_temperature_on_the_judge(monkeypatch) -> None:
    pytest.importorskip("ragas")
    from music_rights_agent import llm

    llm.get_ragas_judge_llm.cache_clear()
    settings = Settings(_env_file=None, anthropic_api_key="a-key")
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    wrapper = ragas_judge()
    llm.get_ragas_judge_llm.cache_clear()

    assert wrapper.bypass_temperature is True
    assert wrapper.langchain_llm.temperature is None


def result(*reasons: str):
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, LLMResult

    def generation(reason: str) -> list[ChatGeneration]:
        meta = {"finish_reason": reason, "stop_reason": reason}  # langchain-anthropic sets both
        return [ChatGeneration(message=AIMessage(content="{}", response_metadata=meta))]

    return LLMResult(generations=[generation(r) for r in reasons])


def test_a_complete_anthropic_answer_counts_as_finished() -> None:
    assert anthropic_finished(result("end_turn"))
    assert anthropic_finished(result("end_turn", "stop_sequence"))


def test_an_answer_cut_by_the_token_limit_does_not_count_as_finished() -> None:
    assert not anthropic_finished(result("max_tokens"))
    assert not anthropic_finished(result("end_turn", "max_tokens"))


def test_ragas_judges_with_the_anthropic_finish_check(monkeypatch) -> None:
    pytest.importorskip("ragas")
    from music_rights_agent import llm

    llm.get_ragas_judge_llm.cache_clear()
    settings = Settings(_env_file=None, anthropic_api_key="a-key")
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    wrapper = ragas_judge()
    llm.get_ragas_judge_llm.cache_clear()

    assert wrapper.is_finished(result("end_turn"))
    assert not wrapper.is_finished(result("max_tokens"))


def test_failed_judge_calls_show_as_missing_scores() -> None:
    rows = [{"context_precision": 1.0, "context_recall": None, "faithfulness": float("nan")},
            {"context_precision": 0.5, "context_recall": 0.5, "faithfulness": 0.0}]

    assert missing_scores(rows) == 2
    assert missing_scores([]) == 0
    assert judge_info(2, 12, None, scores_missing=2).scores_missing == 2
    assert judge_info(2, 12, None).scores_missing is None


def test_a_ragas_run_writes_a_manifest_with_the_judge_and_no_openrouter_cost(tmp_path) -> None:
    source = tmp_path / "result.json"
    source.write_text("{}")
    log = SearchLog(variant="rerank", chunking="section", searches=[])
    judge = judge_info(3, 9, (900, 90), ragas_version="0.4.4")

    path = write_run(tmp_path / "run", log, [(source, 150)], judge, "note", {"means": {}},
                     datetime.now(UTC), 2.0)

    manifest = RunManifest.model_validate_json(path.read_text())
    assert (manifest.stage, manifest.variant) == ("ragas", "rerank")
    assert manifest.judge is not None and manifest.judge.model == "claude-haiku-5-5"
    assert manifest.cost.total_usd == 0.0  # OpenRouter: no calls; the judge is kept apart
    assert manifest.retrieval is None and manifest.datasets[0].n == 150
    assert (tmp_path / "run" / "ragas_scores.json").exists()
