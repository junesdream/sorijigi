"""Retries (call level and node level) and PII masking, without API calls.

A scripted fake chat model sits behind the real create_agent with the real middleware.
Each script item is an exception to raise or an AIMessage to return, one per model call.
"""

import httpx
import openai
import pytest
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from music_rights_agent.config import Settings
from music_rights_agent.graph import agent, builder, retry
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.rag import retriever
from music_rights_agent.schemas.report import Verdict
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.checkpoints import make_serde

REQUEST = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")


def api_error(cls, status: int) -> Exception:
    return cls("boom", response=httpx.Response(status, request=REQUEST), body=None)


RATE_LIMIT = api_error(openai.RateLimitError, 429)
SERVER_ERROR = api_error(openai.InternalServerError, 503)
CONNECTION = openai.APIConnectionError(request=REQUEST)
BAD_REQUEST = api_error(openai.BadRequestError, 400)

FINAL = AIMessage(
    content="",
    tool_calls=[{"name": "Finding", "id": "f1", "args": {
        "check": "spotify", "verdict": "unclear", "reasoning": "ok from model",
        "monetization": "unclear", "monetization_note": "n",
    }}],
)
SEARCH = AIMessage(
    content="",
    tool_calls=[{"name": "search_policy", "args": {"query": "q"}, "id": "s1"}],
)


class ScriptedModel(BaseChatModel):
    script: list
    calls: int = 0
    seen: list = Field(default_factory=list)  # message texts of every call

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        self.seen.append([str(m.content) for m in messages])
        item = self.script[min(self.calls, len(self.script)) - 1]
        if isinstance(item, Exception):
            raise item
        return ChatResult(generations=[ChatGeneration(message=item)])


def make_track(notes: str = "") -> TrackInput:
    return TrackInput(
        title="Song", artist="Artist", ai_tool="none", target_platforms=["spotify"],
        monetize=True, notes=notes,
    )


def setup(monkeypatch, model, **settings) -> None:
    values = {"retry_initial_delay_s": 0, **settings}
    patched = lambda: Settings(_env_file=None, **values)  # noqa: E731
    monkeypatch.setattr(agent, "get_llm", lambda: model)
    monkeypatch.setattr(agent, "get_settings", patched)
    monkeypatch.setattr(retry, "get_settings", patched)
    monkeypatch.setattr(report_node, "get_chunk_metadata", lambda ids: {})
    agent._check_agent.cache_clear()


@pytest.fixture(autouse=True)
def clear_agent_cache():
    yield
    agent._check_agent.cache_clear()


async def run_check(track: TrackInput | None = None) -> dict:
    return await agent.run_check("spotify", ["spotify"], track or make_track())


# --- retries of a single model call --------------------------------------------------------


@pytest.mark.parametrize("error", [RATE_LIMIT, SERVER_ERROR, CONNECTION])
async def test_transient_error_is_retried_once_then_succeeds(monkeypatch, error):
    model = ScriptedModel(script=[error, FINAL])
    setup(monkeypatch, model)
    update = await run_check()
    assert model.calls == 2
    assert update["findings"][0].reasoning == "ok from model"
    assert "errors" not in update


async def test_permanent_transient_error_gives_unclear_finding_with_retry_count(monkeypatch):
    model = ScriptedModel(script=[RATE_LIMIT])
    setup(monkeypatch, model, max_retries=2)
    update = await run_check()
    assert model.calls == 3  # first attempt + 2 retries
    assert update["findings"][0].verdict is Verdict.UNCLEAR
    assert update["findings"][0].reasoning == "The check could not be completed."
    (error,) = update["errors"]
    assert "RateLimitError" in error and "after 2 retries" in error


@pytest.mark.parametrize("max_retries", [0, 1])
async def test_max_retries_comes_from_the_settings(monkeypatch, max_retries):
    model = ScriptedModel(script=[RATE_LIMIT])
    setup(monkeypatch, model, max_retries=max_retries)
    await run_check()
    assert model.calls == max_retries + 1


@pytest.mark.parametrize("error", [BAD_REQUEST, ValueError("programming error")])
async def test_non_transient_error_is_not_retried(monkeypatch, error):
    model = ScriptedModel(script=[error, FINAL])
    setup(monkeypatch, model)
    update = await run_check()
    assert model.calls == 1
    assert update["findings"][0].verdict is Verdict.UNCLEAR
    (message,) = update["errors"]
    assert type(error).__name__ in message and "retr" not in message


# --- retries of a tool call, and limits ----------------------------------------------------


async def test_tool_call_is_retried_and_retries_do_not_count_against_limits(monkeypatch):
    searches = []

    def search(query, sources, k=None):
        searches.append(query)
        if len(searches) == 1:
            raise RATE_LIMIT
        return []

    monkeypatch.setattr(retriever, "search_policy", search)
    # One failed model attempt + one failed search attempt, yet the limits (1 search, 2 model
    # calls) are not exceeded, because they count logical calls, not attempts.
    model = ScriptedModel(script=[RATE_LIMIT, SEARCH, FINAL])
    setup(monkeypatch, model, tool_call_limit=1, model_call_limit=2)
    update = await run_check()
    assert len(searches) == 2 and model.calls == 3
    assert update["findings"][0].reasoning == "ok from model"
    assert "errors" not in update


# --- node-level retry (LangGraph RetryPolicy) ----------------------------------------------


async def run_graph(track: TrackInput) -> dict:
    graph = builder.build_workflow().compile(checkpointer=InMemorySaver(serde=make_serde()))
    config = {"configurable": {"thread_id": "retry-test"}}
    await graph.ainvoke({"track": track}, config=config)
    paused = await graph.aget_state(config)
    assert paused.next == ("human_review",)  # the graph never crashed
    return paused.values


async def test_node_retry_recovers_from_a_transient_error_that_escaped_the_agent(monkeypatch):
    # Attempt 1: three failed calls exhaust the call retries. Attempt 2: succeeds.
    model = ScriptedModel(script=[RATE_LIMIT, RATE_LIMIT, RATE_LIMIT, FINAL])
    setup(monkeypatch, model, max_retries=2)
    state = await run_graph(make_track())
    assert model.calls == 4
    assert state["findings"][0].reasoning == "ok from model"
    assert state["errors"] == []


async def test_node_retry_gives_up_after_two_attempts_with_an_unclear_finding(monkeypatch):
    model = ScriptedModel(script=[RATE_LIMIT])
    setup(monkeypatch, model, max_retries=2)
    state = await run_graph(make_track())
    assert model.calls == 6  # 2 node attempts x (1 call + 2 retries)
    assert state["findings"][0].verdict is Verdict.UNCLEAR
    (error,) = state["errors"]
    assert "after 2 retries" in error and "node attempt 2 of 2" in error


async def test_node_retry_does_not_retry_non_transient_errors(monkeypatch):
    model = ScriptedModel(script=[BAD_REQUEST])
    setup(monkeypatch, model)
    state = await run_graph(make_track())
    assert model.calls == 1
    assert state["findings"][0].verdict is Verdict.UNCLEAR
    assert "node attempt" not in state["errors"][0]


def test_is_transient_classification():
    assert all(retry.is_transient(e) for e in (RATE_LIMIT, SERVER_ERROR, CONNECTION))
    assert retry.is_transient(ConnectionError())
    assert not any(retry.is_transient(e) for e in (BAD_REQUEST, ValueError(), KeyError("x")))
    assert not retry.is_transient(TimeoutError())  # the node timeout is handled separately


# --- PII masking ---------------------------------------------------------------------------

EMAIL, CARD, IP = "jane.doe@example.com", "4111 1111 1111 1111", "192.168.1.10"
PHONE = "+49 170 1234567"


async def test_pii_in_the_track_never_reaches_the_model(monkeypatch):
    track = make_track(f"Mail me at {EMAIL}, card {CARD}, from {IP}.")
    model = ScriptedModel(script=[FINAL])
    setup(monkeypatch, model)
    update = await run_check(track)
    texts = " ".join(text for call in model.seen for text in call)
    assert not any(secret in texts for secret in (EMAIL, CARD, IP))
    for placeholder in ("[REDACTED_EMAIL]", "[REDACTED_CREDIT_CARD]", "[REDACTED_IP]"):
        assert placeholder in texts
    assert EMAIL in track.notes  # the original form data is not changed
    assert update["findings"][0].reasoning == "ok from model"


async def test_tool_results_are_not_redacted(monkeypatch):
    doc = Document(
        page_content=f"Questions? Write to {EMAIL} or see https://support.example.com ({IP}).",
        metadata={"chunk_id": "x::1", "file": "x.md", "url": "https://x", "section": "s"},
    )
    monkeypatch.setattr(retriever, "search_policy", lambda q, s, k=None: [(doc, 0.9)])
    model = ScriptedModel(script=[SEARCH, FINAL])
    setup(monkeypatch, model)
    await run_check()
    second_call = " ".join(model.seen[1])
    assert all(text in second_call for text in (EMAIL, IP, "https://support.example.com"))


async def test_phone_numbers_are_not_detected(monkeypatch):
    model = ScriptedModel(script=[FINAL])
    setup(monkeypatch, model)
    await run_check(make_track(f"Call {PHONE}"))
    assert PHONE in " ".join(text for call in model.seen for text in call)  # known limit
