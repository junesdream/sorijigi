"""evals/manifest.py and the manifest schema: what every run records (no model, no index)."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import manifest
import pytest
from pydantic import ValidationError

from music_rights_agent.config import get_settings
from music_rights_agent.rag import constants as c
from music_rights_agent.schemas.experiment import (
    MANIFEST_VERSION,
    DecisionInfo,
    RunManifest,
    TimingInfo,
)


def minimal() -> RunManifest:
    return RunManifest(
        run_id="r1", started_at=datetime.now(UTC), stage="retrieval", variant="base",
        code=manifest.code_info(), retrieval=manifest.retrieval_info(["filtered"]),
        env=manifest.env_info(),
    )


def test_the_variant_id_follows_the_settings(monkeypatch) -> None:
    settings = get_settings()
    assert manifest.variant_id(settings) == "base"

    monkeypatch.setattr(settings, "rerank", "cross")
    assert manifest.variant_id(settings) == "rerank"
    monkeypatch.setattr(settings, "rewrite", "llm")
    assert manifest.variant_id(settings) == "rerank+rewrite"
    monkeypatch.setattr(settings, "chunking", "heading")
    assert manifest.variant_id(settings) == "rerank+rewrite+chunk-heading"


def test_the_run_id_names_variant_and_stage() -> None:
    run_id = manifest.new_run_id("rerank", "e2e")

    assert run_id.endswith("-rerank-e2e")
    assert run_id[:8].isdigit()


def test_code_info_names_the_commit_the_packages_and_the_lock() -> None:
    info = manifest.code_info()

    assert info.commit is None or len(info.commit) == 40
    assert info.uv_lock_sha256 and len(info.uv_lock_sha256) == 64
    assert "pydantic" in info.packages
    if info.dirty:
        assert info.diff_sha256  # a dirty tree is identified by the hash of its diff


def test_the_retrieval_info_records_every_switch() -> None:
    info = manifest.retrieval_info(["filtered", "unfiltered"])

    assert (info.rerank, info.rewrite) == ("off", "off")
    assert info.candidate_depth == c.CANDIDATE_DEPTH
    assert (info.k_single_source, info.k_per_source) == (4, 2)


def test_reranker_and_rewriter_are_only_recorded_when_they_are_on(monkeypatch) -> None:
    settings = get_settings()
    assert manifest.reranker_info() is None
    assert manifest.rewriter_info(None, 0, 0, None, None) is None

    monkeypatch.setattr(settings, "rerank", "cross")
    monkeypatch.setattr(settings, "rewrite", "llm")
    ran = SimpleNamespace(device="mps", dtype="float16", fallback=None)
    reranker = manifest.reranker_info(cold_start=2.5, pairs=40, longer=1, encoder=ran)
    rewriter = manifest.rewriter_info(None, calls=10, cached=2, tokens=(100, 20), failures=0)

    assert reranker is not None and reranker.revision == c.RERANK_REVISION
    assert reranker.weights_format == "safetensors" and reranker.cold_start_seconds == 2.5
    assert (reranker.device, reranker.dtype, reranker.device_fallback) == ("mps", "float16", None)
    assert reranker.max_length == c.RERANK_MAX_LENGTH
    assert manifest.reranker_info().device is None  # a model that never ran has no device
    assert rewriter is not None and len(rewriter.prompt_sha256) == 64
    assert (rewriter.calls, rewriter.cached, rewriter.tokens_in) == (10, 2, 100)


def test_stage_stats_are_percentiles_in_ms() -> None:
    stats = manifest.stage_stats([10.0, 20.0, 30.0, 40.0, 1000.0])

    assert (stats.n, stats.p50_ms) == (5, 30.0)
    assert stats.p95_ms > 800


def test_a_manifest_round_trips_through_json(tmp_path) -> None:
    original = minimal()
    original.timing = TimingInfo(wall_seconds=1.5, stages={"search": manifest.stage_stats([5.0])})
    original.decision = DecisionInfo(thresholds={"x": 1}, passed=False, reasons=["why"])

    path = manifest.write_manifest(tmp_path / "run", original)

    again = RunManifest.model_validate(json.loads(path.read_text()))
    assert again == original
    assert again.manifest_version == MANIFEST_VERSION
    assert again.decision is not None and again.decision.passed is False


def test_unknown_manifest_fields_are_rejected() -> None:
    data = json.loads(minimal().model_dump_json())
    data["made_up"] = 1

    with pytest.raises(ValidationError):
        RunManifest.model_validate(data)


def test_unmeasured_values_are_none_not_zero() -> None:
    result = minimal()

    assert result.cost.total_usd is None
    assert result.timing.wall_seconds is None
    assert result.env.idle_machine is None  # only the operator can say it


def test_file_refs_hash_the_content(tmp_path) -> None:
    path = tmp_path / "result.json"
    path.write_text("abc")

    ref = manifest.file_ref(path)

    assert ref.sha256 == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_the_plan_is_referenced_when_it_exists() -> None:
    ref = manifest.plan_ref()

    assert ref is not None and ref.path.endswith("retrieval_experiment_plan.md")


def test_peak_memory_is_a_positive_number_of_mb() -> None:
    assert 10 < manifest.peak_rss_mb() < 200_000


def test_a_build_has_a_time_only_when_the_index_was_rebuilt() -> None:
    from types import SimpleNamespace

    rebuilt = SimpleNamespace(rebuilt=True, build_seconds=12.5)
    current = SimpleNamespace(rebuilt=False, build_seconds=0.0)

    assert manifest.build_seconds_of(rebuilt) == 12.5
    assert manifest.build_seconds_of(current) is None
