"""Check limits and failures in run_check, without API calls.

Most tests replace the inner agent with a fake. One test runs the real create_agent with the
real limit middleware on a fake tool-calling chat model.
"""

import asyncio

import pytest
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from music_rights_agent.config import Settings
from music_rights_agent.graph import agent
from music_rights_agent.rag import retriever
from music_rights_agent.schemas.report import CHECK_ERROR_MAX_LENGTH, CheckResult, Finding, Verdict
from music_rights_agent.schemas.track import TrackInput

TRACK = TrackInput(
    title="Song", artist="Artist", ai_tool="suno", target_platforms=["spotify"], monetize=True
)
FINDING = Finding(
    check="spotify", verdict=Verdict.UNCLEAR, reasoning="r", monetization="unclear",
    monetization_note="n",
)


def use_settings(monkeypatch, **values) -> None:
    monkeypatch.setattr(agent, "get_settings", lambda: Settings(_env_file=None, **values))
    agent._check_agent.cache_clear()


@pytest.fixture(autouse=True)
def clear_agent_cache():
    yield
    agent._check_agent.cache_clear()


class FakeAgent:
    def __init__(self, behaviour):
        self.behaviour = behaviour

    async def ainvoke(self, _input):
        return await self.behaviour()


def use_agent(monkeypatch, behaviour) -> None:
    monkeypatch.setattr(agent, "_check_agent", lambda sources: FakeAgent(behaviour))


def assert_stopped(update: dict, error_part: str) -> None:
    (finding,) = update["findings"]
    assert finding.verdict is Verdict.UNCLEAR
    assert finding.monetization == "unclear"
    assert error_part in finding.reasoning and error_part in finding.monetization_note
    assert update["errors"] == [f"spotify: {finding.reasoning}"]
    assert update["usage"][0].node == "spotify"  # usage is recorded even when stopped


async def test_success_returns_finding_and_usage(monkeypatch):
    async def behaviour():
        return {"structured_response": FINDING}

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    assert update["findings"] == [FINDING]
    assert "errors" not in update
    assert update["usage"][0].cost_usd == 0.0  # no model call happened in the fake


def test_the_default_node_timeout_leaves_room_for_a_rejected_answer() -> None:
    """Trace of 2026-12-04 (docs/design/observability.md): one structured answer took 25-62 s, and
    a rejected answer is repeated; 90 s stopped a check after two of them."""
    assert Settings(_env_file=None).node_timeout_s == 120


async def test_timeout_gives_unclear_finding_and_error(monkeypatch):
    async def behaviour():
        await asyncio.sleep(5)

    use_settings(monkeypatch, node_timeout_s=0.05)
    use_agent(monkeypatch, behaviour)
    assert_stopped(await agent.run_check("spotify", ["spotify"], TRACK), "timed out after 0.05 s")


async def test_model_call_limit_gives_unclear_finding(monkeypatch):
    async def behaviour():
        raise ModelCallLimitExceededError(
            thread_count=8, run_count=8, thread_limit=None, run_limit=8
        )

    use_settings(monkeypatch, model_call_limit=8)
    use_agent(monkeypatch, behaviour)
    assert_stopped(await agent.run_check("spotify", ["spotify"], TRACK), "model call limit (8)")


async def test_tool_call_limit_gives_unclear_finding(monkeypatch):
    async def behaviour():
        raise ToolCallLimitExceededError(
            thread_count=7, run_count=7, thread_limit=None, run_limit=6, tool_name="search_policy"
        )

    use_settings(monkeypatch, tool_call_limit=6)
    use_agent(monkeypatch, behaviour)
    assert_stopped(await agent.run_check("spotify", ["spotify"], TRACK), "search call limit (6)")


async def test_other_errors_are_recorded_without_crashing(monkeypatch):
    async def behaviour():
        raise RuntimeError("boom")

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    assert update["findings"][0].verdict is Verdict.UNCLEAR
    assert update["errors"] == [f"spotify: RuntimeError: {agent.FAILED_NOTE}"]


async def test_the_exception_text_stays_out_of_the_finding_and_the_errors(monkeypatch):
    async def behaviour():
        raise RuntimeError("Error code: 402 - insufficient credits for key sk-or-v1-abc123")

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    (finding,) = update["findings"]
    everything = " ".join([*update["errors"], finding.reasoning, finding.monetization_note])
    assert "402" not in everything and "sk-or" not in everything and "credits" not in everything


async def test_the_error_is_bounded_even_for_a_very_long_exception(monkeypatch):
    class ProviderError(Exception):
        pass

    ProviderError.__name__ = "ProviderError" * 40  # a pathological type name: 520 characters

    async def behaviour():
        raise ProviderError("x" * 10_000)

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    message = update["errors"][0].removeprefix("spotify: ")
    assert len(message) <= CHECK_ERROR_MAX_LENGTH
    CheckResult(
        check="spotify", verdict="unclear", monetization="unclear", monetization_note="n",
        intended_monetization=True, reasoning="r", error=message,
    )  # the report schema accepts it


async def test_an_answer_without_a_structured_response_is_a_clear_error(monkeypatch):
    async def behaviour():
        return {"messages": []}  # the agent ended without a Finding

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    assert_stopped(update, "the model returned no structured answer")
    assert "KeyError" not in update["errors"][0]


def refused(**metadata) -> dict:
    """What the agent returns when the provider ends the answer: a refusal sentence, no Finding."""
    message = AIMessage(content="I'm sorry, but I cannot assist with that request.",
                        response_metadata=metadata)
    return {"messages": [message]}


@pytest.mark.parametrize("metadata", [{"finish_reason": "content_filter"},
                                      {"stop_reason": "refusal"}])
async def test_a_provider_refusal_is_a_clear_unclear_finding_with_its_reason(
    monkeypatch, metadata
):
    async def behaviour():
        return refused(**metadata)

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    assert_stopped(update, "content filter")
    (finding,) = update["findings"]
    assert finding.reasoning == agent.REFUSED_NOTE and "not a verdict" in finding.reasoning
    assert "no structured answer" not in update["errors"][0]
    assert len(agent.REFUSED_NOTE) <= CHECK_ERROR_MAX_LENGTH  # fits CheckResult.error


async def test_a_refusal_text_without_a_provider_signal_stays_a_plain_error(monkeypatch):
    async def behaviour():
        return refused(finish_reason="stop")  # the model itself wrote a sentence and stopped

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    assert_stopped(update, "the model returned no structured answer")


async def test_a_refusal_in_an_earlier_message_does_not_count(monkeypatch):
    async def behaviour():
        earlier = refused(finish_reason="content_filter")["messages"]
        later = AIMessage(content="done", response_metadata={"finish_reason": "stop"})
        return {"messages": [*earlier, later]}

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    assert_stopped(update, "the model returned no structured answer")


def test_the_refusal_check_ignores_results_without_model_messages() -> None:
    assert not agent.provider_refused({})
    assert not agent.provider_refused({"messages": []})
    assert not agent.provider_refused({"messages": [object()]})


async def test_a_refusal_note_passes_the_report_schema(monkeypatch):
    async def behaviour():
        return refused(finish_reason="content_filter")

    use_settings(monkeypatch)
    use_agent(monkeypatch, behaviour)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    message = update["errors"][0].removeprefix("spotify: ")
    CheckResult(
        check="spotify", verdict="unclear", monetization="unclear", monetization_note=message,
        intended_monetization=True, reasoning=message, error=message,
    )


class FakeToolModel(BaseChatModel):
    """Always asks for another search; reports tokens and cost like OpenRouter."""

    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake-tool-model"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        message = AIMessage(
            content="",
            tool_calls=[{"name": "search_policy", "args": {"query": "q"}, "id": f"c{self.calls}"}],
            usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110},
            response_metadata={"token_usage": {"cost": 0.001}},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])


@pytest.mark.parametrize(
    ("limits", "error_part", "model_calls"),
    [
        ({"tool_call_limit": 2, "model_call_limit": 20}, "search call limit (2)", 3),
        ({"tool_call_limit": 20, "model_call_limit": 3}, "model call limit (3)", 3),
    ],
)
async def test_real_limit_middleware_stops_a_search_loop(
    monkeypatch, limits, error_part, model_calls
):
    model = FakeToolModel()
    monkeypatch.setattr(retriever, "search_policy", lambda query, sources, k=None: [])
    monkeypatch.setattr(agent, "get_llm", lambda: model)
    use_settings(monkeypatch, **limits)
    update = await agent.run_check("spotify", ["spotify"], TRACK)
    assert_stopped(update, error_part)
    usage = update["usage"][0]
    assert model.calls == model_calls
    assert (usage.tokens_in, usage.tokens_out) == (100 * model_calls, 10 * model_calls)
    assert usage.cost_usd == pytest.approx(0.001 * model_calls)
    assert update["total_cost_usd"] == pytest.approx(0.001 * model_calls)
