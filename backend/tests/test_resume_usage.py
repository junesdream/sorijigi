"""A node that is re-run after an interruption keeps the usage of the calls already made.

The inner agent made its model call (its messages are checkpointed in its own namespace), then
the run is cancelled. On resume the agent continues from its checkpoint without repeating that
call, so the callbacks of the new attempt see nothing. The usage must come from the saved
messages: 0 tokens and 0.0 cost would hide money that was spent.
"""

import asyncio
import itertools
from types import SimpleNamespace
from typing import Annotated, Any, TypedDict

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from music_rights_agent.graph import agent as agent_module
from music_rights_agent.graph import builder
from music_rights_agent.graph.builder import DURABILITY
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.graph.usage import UsageRecorder
from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.track import TrackInput

CONFIG = builder.run_config("usage-resume")
TRACK = TrackInput(title="Song", artist="Artist", ai_tool="suno",
                   target_platforms=["spotify"], monetize=True)


def reply(cost: float | None = 0.007) -> AIMessage:
    raw: dict[str, Any] = {"prompt_tokens": 400, "completion_tokens": 30}
    if cost is not None:
        raw["cost"] = cost
    return AIMessage(
        content="x",
        usage_metadata={"input_tokens": 400, "output_tokens": 30, "total_tokens": 430},
        response_metadata={"token_usage": raw},
    )


def llm_result(message: AIMessage) -> LLMResult:
    return LLMResult(generations=[[ChatGeneration(message=message)]])


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    structured_response: Finding


@pytest.fixture
def agent_hooks(monkeypatch) -> SimpleNamespace:
    """Replaces the check agent by a two-step graph: a fake model call, then a `tail` step.

    The first call of `tail` blocks (when `block_tail` is set) so the test can cancel the run
    after the model call. The agent has no checkpointer of its own: it uses the one of the graph
    it runs in, exactly like create_agent.
    """
    hooks = SimpleNamespace(
        model_calls=0, tail_started=asyncio.Event(), block_tail=True
    )
    model = GenericFakeChatModel(messages=(reply() for _ in itertools.count()))

    async def call_model(state: AgentState) -> dict:
        hooks.model_calls += 1
        return {"messages": [await model.ainvoke(state["messages"])]}

    async def tail(state: AgentState) -> dict:
        if hooks.block_tail:
            hooks.block_tail = False
            hooks.tail_started.set()
            await asyncio.Event().wait()
        finding = Finding(check="license", verdict="unclear", reasoning="r",
                          monetization="unclear", monetization_note="n")
        return {"structured_response": finding}

    inner = StateGraph(AgentState)
    inner.add_node("model", call_model)
    inner.add_node("tail", tail)
    inner.add_edge(START, "model")
    inner.add_edge("model", "tail")
    inner.add_edge("tail", END)
    fake_agent = inner.compile()
    monkeypatch.setattr(agent_module, "_check_agent", lambda sources: fake_agent)
    monkeypatch.setattr(agent_module, "verify_citations", lambda finding: finding)
    monkeypatch.setattr(report_node, "get_chunk_metadata", lambda ids: {})
    return hooks


async def test_resumed_node_keeps_the_usage_of_the_call_made_before_the_interruption(
    tmp_path, agent_hooks
):
    async with builder.build_graph(tmp_path / "app.db") as graph:
        run = asyncio.create_task(graph.ainvoke({"track": TRACK}, CONFIG, durability=DURABILITY))
        await asyncio.wait_for(agent_hooks.tail_started.wait(), 5)
        run.cancel()  # after the model call of license_check, before its result is saved
        with pytest.raises(asyncio.CancelledError):
            await run
        assert (await graph.aget_state(CONFIG)).next == ("license_check",)

        state = await graph.ainvoke(None, CONFIG, durability=DURABILITY)  # resume

    license_usage = state["usage"][0]
    assert license_usage.node == "license_check"
    assert (license_usage.tokens_in, license_usage.tokens_out) == (400, 30)
    assert license_usage.cost_usd == pytest.approx(0.007)
    # license once (not repeated on resume) + spotify once
    assert agent_hooks.model_calls == 2
    assert state["total_cost_usd"] == pytest.approx(0.014)  # the budget sees the earlier call


def test_earlier_calls_are_added_to_the_calls_made_now() -> None:
    recorder = UsageRecorder()
    recorder.on_chat_model_start({}, [[]])  # one call made now ...
    recorder.on_llm_end(llm_result(reply(0.002)))

    recorder.include_earlier_calls([reply(0.005), reply(0.002)])  # ... after one earlier call

    usage = recorder.snapshot("n", 0.0)
    assert (usage.tokens_in, usage.tokens_out) == (800, 60)
    assert usage.cost_usd == pytest.approx(0.007)


def test_cost_of_an_earlier_call_without_cost_makes_the_total_unknown() -> None:
    recorder = UsageRecorder()

    recorder.include_earlier_calls([reply(None), reply(0.005)])

    usage = recorder.snapshot("n", 0.0)
    assert usage.tokens_in == 800
    assert usage.cost_usd is None  # never a partial sum (the report then says: incomplete)


def test_without_earlier_calls_nothing_is_added() -> None:
    recorder = UsageRecorder()
    recorder.on_chat_model_start({}, [[]])
    recorder.on_llm_end(llm_result(reply(0.002)))

    recorder.include_earlier_calls([reply(0.002)])  # the message of the call made now

    assert recorder.snapshot("n", 0.0).tokens_in == 400
