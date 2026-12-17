"""evals/retrieval_eval.py (rows from a search trace) and evals/retrieval_cases.py."""

import json
from pathlib import Path

import pytest
import retrieval_cases as rc
import retrieval_eval as ev
from retrieval_report import experiment_summary, stratum_summary, summary

from music_rights_agent.schemas.retrieval import Hit, SearchTrace, StageTimings

POLICIES_DIR = Path(__file__).resolve().parents[1] / "data" / "policies"


def hit(file: str, section: str, score: float = 0.5, chars: int = 100) -> Hit:
    return Hit(chunk_id=f"{file}::{section}", file=file, section=section, source="s",
               score=score, vector_score=score, chars=chars)


def trace(node: list[Hit], ranked: list[Hit], **kw) -> SearchTrace:
    return SearchTrace(query="q", sources=["s"], chunking="section", depth=20, k_final=len(node),
                       hits=node, ranked=ranked, timings=StageTimings(search_ms=12.5), **kw)


def case(sections: tuple[str, ...] = ("Right",)) -> rc.Case:
    return rc.Case("v2", "v2-01", "question?", ["s"], "a.md", sections)


def test_a_hit_in_the_node_view_counts_for_the_agent_and_the_ranked_view_for_mrr() -> None:
    node = [hit("b.md", "X"), hit("a.md", "Right")]
    ranked = [*node, hit("c.md", "Y"), hit("a.md", "Other")]

    row = ev.run_case(trace(node, ranked), case(), "filtered", pool=9)

    assert (row["file_hit1"], row["file_hit3"]) == (0, 1)
    assert (row["section_hit1"], row["section_hit3"]) == (0, 1)
    assert row["section_rank"] == 2 and row["mrr20"] == 0.5
    assert row["node_recall"] == 1 and row["pool_gt4"] is True
    assert row["context_chars"] == 200 and row["search_ms"] == 12.5


def test_a_chunk_that_only_the_ranked_list_has_does_not_reach_the_agent() -> None:
    node = [hit("b.md", "X"), hit("b.md", "Y")]
    ranked = [*node, hit("c.md", "Z"), hit("a.md", "Right")]

    row = ev.run_case(trace(node, ranked), case(), "filtered", pool=2)

    assert row["node_recall"] == 0 and row["section_hit3"] == 0
    assert row["section_rank20"] == 4 and row["mrr20"] == 0.25
    assert row["pool_gt4"] is False


def test_distinct_sections_stop_one_section_from_filling_the_top_3() -> None:
    node = [hit("b.md", "X")]
    ranked = [hit("b.md", "X"), hit("b.md", "X"), hit("b.md", "X"), hit("a.md", "Right")]

    row = ev.run_case(trace(node, ranked), case(), "filtered", pool=5)

    assert row["section_hit3_distinct"] == 1  # the 4th chunk is the 2nd distinct section
    assert row["section_rank20"] == 4  # but the plain rank of the chunk is 4


def test_a_second_acceptable_section_counts() -> None:
    node = [hit("a.md", "Alternative")]

    row = ev.run_case(trace(node, node), case(("Right", "Alternative")), "filtered", pool=1)

    assert row["section_hit1"] == 1 and row["expected_section"] == "Right"


def test_a_case_without_a_section_label_scores_the_file_only() -> None:
    node = [hit("a.md", "Anything")]

    row = ev.run_case(trace(node, node), case(()), "filtered", pool=1)

    assert row["section_hit1"] == "" and row["section_hit3_distinct"] == ""
    assert row["mrr20"] == 1.0 and row["file_hit1"] == 1


def test_an_empty_result_is_a_miss_not_a_crash() -> None:
    row = ev.run_case(trace([], []), case(), "unfiltered", pool=1)

    assert row["file_hit3"] == 0 and row["top1_file"] == "" and row["mrr20"] == 0.0


def test_rewrite_and_rerank_columns_are_empty_when_the_stages_are_off() -> None:
    row = ev.run_case(trace([hit("a.md", "Right")], []), case(), "filtered", pool=1)

    assert row["rewrite_ms"] == "" and row["rerank_ms"] == "" and row["rewritten_query"] == ""


def test_the_legacy_columns_are_a_prefix_of_the_experiment_columns() -> None:
    assert ev.FIELDS[:3] == ["set", "filter", "id"]
    assert set(ev.FIELDS).isdisjoint(ev.EXTRA_FIELDS)
    assert "section_hit3" in ev.FIELDS and "mrr20" in ev.EXTRA_FIELDS


def test_the_pools_are_counted_on_the_baseline_chunks() -> None:
    pools = ev.pool_by_source(POLICIES_DIR)

    assert sum(pools.values()) == 93
    assert pools["spotify"] > 4 and pools["apple_music"] == 4


def test_the_summaries_render_for_the_rows_of_a_run() -> None:
    node = [hit("a.md", "Right")]
    rows = [ev.run_case(trace(node, node), case(), mode, pool=9) for mode in ev.FILTERS]

    for table in (summary(rows), experiment_summary(rows), stratum_summary(rows)):
        assert "| v2 |" in table or "pool > 4" in table


def test_the_development_sets_load_with_their_labels() -> None:
    cases = rc.load_cases(POLICIES_DIR, rc.DEV_SETS)

    assert {c.set for c in cases} == {"p1", "v2", "agent"}
    assert len(cases) == 40
    p1 = [c for c in cases if c.set == "p1"]
    assert all(c.expected_sections == () for c in p1)  # p1 labels the file only
    v2 = next(c for c in cases if c.set == "v2")
    assert v2.expected_section and v2.sources  # the filter is the source of the expected file


def test_a_held_out_set_that_is_not_written_says_so() -> None:
    if rc.set_path("h-ret").exists():
        pytest.skip("the held-out set exists")

    with pytest.raises(SystemExit, match="not written yet"):
        rc.load_cases(POLICIES_DIR, ("h-ret",))


def test_a_second_acceptable_section_is_read_from_the_file(tmp_path, monkeypatch) -> None:
    path = tmp_path / "heldout.json"
    path.write_text(json.dumps([{
        "id": "h-01", "question": "q", "expected_source": "suno_terms.md",
        "expected_section": "A", "also_acceptable_sections": ["B"]}]))
    monkeypatch.setitem(rc.FILES, "h-ret", str(path))
    monkeypatch.setattr(rc, "HERE", Path("/"))

    cases = rc.load_cases(POLICIES_DIR, ("h-ret",))

    assert cases[0].expected_sections == ("A", "B") and cases[0].expected_file == "suno_terms.md"


class FakePipeline:
    """A search stand-in: `answers` is a list of (chunk id, score) lists, one per call."""

    def __init__(self, answers: list[list[tuple[str, float]]]) -> None:
        self.answers = list(answers)

    def run(self, query, sources, k=None, depth=None, keep_ranked=False):
        found = self.answers.pop(0)
        return [], trace([hit(i, "s", score) for i, score in found], [])


def one_case() -> list[rc.Case]:
    return [case()]


def test_the_control_passes_when_the_depth_20_view_equals_the_plain_search() -> None:
    deep = FakePipeline([[("a", 0.9)], [("b", 0.8)]])  # two modes
    plain = FakePipeline([[("a", 0.9)], [("b", 0.8)]])

    assert ev.control(deep, one_case(), plain) == (0, 0)


def test_the_control_fails_when_the_deep_view_has_another_chunk() -> None:
    deep = FakePipeline([[("a", 0.9)], [("b", 0.8)]])
    plain = FakePipeline([[("x", 0.9)], [("b", 0.8)]])

    assert ev.control(deep, one_case(), plain) == (1, 0)


def test_the_control_fails_when_a_score_moves_more_than_a_tie() -> None:
    deep = FakePipeline([[("a", 0.9)], [("b", 0.8)]])
    plain = FakePipeline([[("a", 0.7)], [("b", 0.8)]])

    assert ev.control(deep, one_case(), plain) == (1, 0)


def test_the_control_accepts_the_score_noise_of_two_identical_calls() -> None:
    deep = FakePipeline([[("a", 0.7260), ("b", 0.6819)], [("c", 0.5)]])
    plain = FakePipeline([[("a", 0.7264), ("b", 0.6833)], [("c", 0.5)]])

    assert ev.control(deep, one_case(), plain) == (0, 0)


def test_the_control_counts_near_tied_chunks_in_another_order_as_a_reorder_not_an_error() -> None:
    deep = FakePipeline([[("a", 0.63465), ("b", 0.63463)], [("c", 0.5)]])
    plain = FakePipeline([[("b", 0.63461), ("a", 0.63464)], [("c", 0.5)]])

    assert ev.control(deep, one_case(), plain) == (0, 1)
