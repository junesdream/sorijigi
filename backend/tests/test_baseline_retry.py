"""evals/baseline_eval.py: the retry is what decides the tool error (harness against loop).

A fake model that searches first, a fake index, no API calls.
"""

import baseline_eval as be
import baseline_faults as bf
import pytest
from baseline_helpers import CASE, TRACK
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables.config import var_child_runnable_config

from music_rights_agent.config import Settings
from music_rights_agent.graph import agent, retry
from music_rights_agent.rag import retriever


class SearchThenAnswer(BaseChatModel):
    """Calls search_policy first, answers with a Finding once it has the tool result."""

    @property
    def _llm_type(self) -> str:
        return "search-then-answer"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if any(isinstance(m, ToolMessage) for m in messages):
            message = AIMessage(content="", tool_calls=[{"name": "Finding", "id": "f", "args": {
                "check": "spotify", "verdict": "unclear", "reasoning": "from the model",
                "monetization": "unclear", "monetization_note": "n"}}])
        else:
            message = AIMessage(content="", tool_calls=[
                {"name": "search_policy", "id": "s", "args": {"query": "q"}}])
        return ChatResult(generations=[ChatGeneration(message=message)])


def use_agent(monkeypatch, max_retries: int) -> bf.Faults:
    settings = lambda: Settings(  # noqa: E731
        _env_file=None, retry_initial_delay_s=0, max_retries=max_retries)
    doc = Document(page_content="Policy text.", metadata={
        "chunk_id": "s::1", "file": "s.md", "url": "https://s", "section": "Rules"})
    monkeypatch.setattr(agent, "get_llm", lambda: SearchThenAnswer())
    monkeypatch.setattr(agent, "get_settings", settings)
    monkeypatch.setattr(retry, "get_settings", settings)
    monkeypatch.setattr(retriever, "search_policy",
                        bf.failing_once(lambda query, sources, k=None: [(doc, 0.9)]))
    agent._check_agent.cache_clear()
    return bf.Faults("spotify")


@pytest.fixture(autouse=True)
def clear_agent_cache():
    yield
    agent._check_agent.cache_clear()


async def test_the_harness_retries_the_tool_error_and_the_check_succeeds(monkeypatch) -> None:
    faults = use_agent(monkeypatch, max_retries=2)
    token = bf.ARMED.set(faults)
    try:
        update = await agent.run_check("spotify", ["spotify"], TRACK)
    finally:
        bf.ARMED.reset(token)
    assert faults.fired and "errors" not in update
    assert update["findings"][0].reasoning == "from the model"


async def test_the_simple_loop_loses_the_check_to_the_same_tool_error(monkeypatch) -> None:
    faults = use_agent(monkeypatch, max_retries=0)
    token = bf.ARMED.set(faults)
    try:
        update = await agent.run_check("spotify", ["spotify"], TRACK)
    finally:
        bf.ARMED.reset(token)
    assert faults.fired and update["errors"] and update["findings"][0].reasoning != "from the model"
    assert update["findings"][0].verdict.value == "unclear"


async def test_the_simple_arm_survives_the_tool_error_without_a_graph_config(monkeypatch) -> None:
    """Regression (crash+tool): the failed check reaches run_check's error path, which asks
    LangGraph for the node attempt. The arm must not leave a runnable config without the graph's
    keys behind: that raised KeyError: 'configurable' and ended every simple run at once."""
    settings = Settings(_env_file=None, retry_initial_delay_s=0, max_retries=2)
    doc = Document(page_content="Policy text.", metadata={
        "chunk_id": "s::1", "file": "s.md", "url": "https://s", "section": "Rules"})
    monkeypatch.setattr(agent, "get_llm", lambda: SearchThenAnswer())
    for module in (agent, retry, bf):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(retriever, "search_policy", lambda query, sources, k=None: [(doc, 0.9)])
    agent._check_agent.cache_clear()
    with bf.simple_arm_settings(tool_error=True):  # no call retry: the tool error fails the check
        result = await be.run_simple(CASE, delay=0, tool_error=True)
    assert result.completed is False and result.repeated >= 1
    assert len(result.errors) == 1
    assert result.errors[0].startswith("apple_music: APIConnectionError")
    assert var_child_runnable_config.get() is None and bf.ARM_USAGE.get() is None  # nothing left
