"""retrieval_mode=fixed, model side: one model call without a tool, corrections, PII, eval output.

No API calls. Setting, queries and prompt are in test_fixed_search_retrieval.py.
"""

import sys
from pathlib import Path

import pytest
from fixed_search_helpers import EMAIL, Searches, doc, make_track
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.graph import END, START, StateGraph
from pydantic import Field
from typing_extensions import TypedDict

from music_rights_agent.config import Settings
from music_rights_agent.graph import agent, fixed_search, retry
from music_rights_agent.graph.prompts import FIXED_SYSTEM_PROMPT
from music_rights_agent.rag import retriever

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))

import reporting  # noqa: E402
from run_cases import SearchRecorder  # noqa: E402

# --- one model call, no tool ---------------------------------------------------------------

FINAL = AIMessage(
    content="",
    tool_calls=[{"name": "Finding", "id": "f1", "args": {
        "check": "spotify", "verdict": "unclear", "reasoning": "from the model",
        "monetization": "unclear", "monetization_note": "n",
    }}],
)
INVALID = AIMessage(
    content="",
    tool_calls=[{"name": "Finding", "id": "f2", "args": {"check": "spotify", "verdict": "maybe"}}],
)


class ScriptedModel(BaseChatModel):
    script: list
    calls: int = 0
    seen: list = Field(default_factory=list)  # message texts of every call
    bound: list = Field(default_factory=list)  # tool names offered to the model

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.bound = [getattr(t, "__name__", None) or getattr(t, "name", str(t)) for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        self.seen.append([str(m.content) for m in messages])
        item = self.script[min(self.calls, len(self.script)) - 1]
        return ChatResult(generations=[ChatGeneration(message=item)])


def use_fixed(monkeypatch, model, mode="fixed", **values) -> None:
    settings = lambda: Settings(  # noqa: E731
        _env_file=None, retry_initial_delay_s=0, retrieval_mode=mode, **values
    )
    monkeypatch.setattr(agent, "get_llm", lambda: model)
    monkeypatch.setattr(agent, "get_settings", settings)
    monkeypatch.setattr(retry, "get_settings", settings)
    agent._fixed_agent.cache_clear()
    agent._check_agent.cache_clear()


@pytest.fixture(autouse=True)
def clear_agent_caches():
    yield
    agent._fixed_agent.cache_clear()
    agent._check_agent.cache_clear()


async def test_fixed_mode_makes_one_model_call_and_offers_no_search_tool(
    monkeypatch, searches
) -> None:
    model = ScriptedModel(script=[FINAL])
    use_fixed(monkeypatch, model)
    update = await agent.run_check("spotify", ["spotify"], make_track())
    assert update["findings"][0].reasoning == "from the model"
    assert "errors" not in update
    assert model.calls == 1
    assert model.bound == ["Finding"]  # only the answer schema, no search_policy
    assert len(searches.calls) == 2


async def test_the_model_sees_the_fixed_prompt_and_the_policy_text(monkeypatch, searches) -> None:
    model = ScriptedModel(script=[FINAL])
    use_fixed(monkeypatch, model)
    await agent.run_check("spotify", ["spotify"], make_track())
    texts = model.seen[0]
    assert texts[0] == FIXED_SYSTEM_PROMPT
    assert "chunk_id: a::1" in texts[1] and "<track>" in texts[2]


async def test_pii_in_the_track_is_masked_but_the_policy_text_stays_intact(monkeypatch) -> None:
    searches = Searches({q: [doc("a::1", f"Questions? Write to {EMAIL}.")]
                         for q in fixed_search.PLATFORM_QUERIES})
    monkeypatch.setattr(retriever, "search_policy", searches)
    model = ScriptedModel(script=[FINAL])
    use_fixed(monkeypatch, model)
    await agent.run_check("spotify", ["spotify"], make_track("Mail me at jane.doe@example.com"))
    policy, task = model.seen[0][1], model.seen[0][2]
    assert EMAIL in policy
    assert "jane.doe@example.com" not in task and "[REDACTED_EMAIL]" in task


async def test_an_invalid_answer_goes_back_to_the_model_once_for_a_correction(
    monkeypatch, searches
) -> None:
    model = ScriptedModel(script=[INVALID, FINAL])
    use_fixed(monkeypatch, model)
    update = await agent.run_check("spotify", ["spotify"], make_track())
    assert model.calls == 2  # same handling as agent mode (ToolStrategy default)
    assert update["findings"][0].reasoning == "from the model"
    assert "errors" not in update
    assert "maybe" not in " ".join(model.seen[0])  # the first call had the clean prompt
    assert any("error" in text.lower() for text in model.seen[1])  # the correction request


async def test_corrections_are_bounded_by_the_model_call_limit(monkeypatch, searches) -> None:
    model = ScriptedModel(script=[INVALID])  # invalid every time
    use_fixed(monkeypatch, model, model_call_limit=2)
    update = await agent.run_check("spotify", ["spotify"], make_track())
    assert model.calls == 2
    assert "model call limit (2)" in update["errors"][0]


async def test_agent_mode_does_not_search_up_front(monkeypatch, searches) -> None:
    model = ScriptedModel(script=[FINAL])
    use_fixed(monkeypatch, model, mode="agent")
    await agent.run_check("spotify", ["spotify"], make_track())
    assert searches.calls == []  # the agent would call the tool itself
    assert "search_policy" in model.bound


# --- eval output ---------------------------------------------------------------------------


class State(TypedDict):
    done: bool


async def test_the_eval_log_gets_the_fixed_searches_per_check(searches) -> None:
    async def node(_: State) -> dict:
        await fixed_search.build_messages("spotify", ["spotify"], make_track())
        return {"done": True}

    graph = StateGraph(State)
    graph.add_node("spotify", node)
    graph.add_edge(START, "spotify")
    graph.add_edge("spotify", END)
    recorder = SearchRecorder()
    await graph.compile().ainvoke({"done": False}, {"callbacks": [recorder]})
    calls = recorder.searches["spotify"]
    assert [c.query for c in calls] == list(fixed_search.PLATFORM_QUERIES)
    assert calls[0].chunks == ["a::1.md::Rules (0.90)"]


def test_the_summary_and_the_json_name_the_retrieval_mode(tmp_path, capsys) -> None:
    reporting.print_summary([], 1.0, False, "some/model", "fixed")
    assert "model: some/model | retrieval: fixed" in capsys.readouterr().out
    out = tmp_path / "r.json"
    reporting.write_json(
        out, [], model="some/model", retrieval="fixed", runs=1, total_seconds=1.0,
        confirmed_only=False,
    )
    assert '"retrieval": "fixed"' in out.read_text("utf-8")
