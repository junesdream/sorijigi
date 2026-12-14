"""AGENT_PROVIDER: the agent model may call the Anthropic API directly (evals only). No network."""

import pytest
from langchain.agents.structured_output import ProviderStrategy, ToolStrategy
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import ValidationError

from music_rights_agent import llm
from music_rights_agent.config import Settings
from music_rights_agent.graph import agent
from music_rights_agent.graph.usage import UsageRecorder


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("AGENT_PROVIDER", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def use_settings(monkeypatch, **values) -> Settings:
    settings = Settings(_env_file=None, openrouter_api_key="or-key", **values)
    monkeypatch.setattr(llm, "get_settings", lambda: settings)
    llm.get_llm.cache_clear()
    llm.get_embeddings.cache_clear()
    return settings


@pytest.fixture(autouse=True)
def fresh_clients():
    yield
    llm.get_llm.cache_clear()
    llm.get_embeddings.cache_clear()
    agent._check_agent.cache_clear()
    agent._fixed_agent.cache_clear()


# --- settings ------------------------------------------------------------------------------


def test_the_default_provider_is_openrouter_without_an_anthropic_key() -> None:
    settings = Settings(_env_file=None)
    assert settings.agent_provider == "openrouter"
    assert settings.anthropic_api_key == ""


def test_the_provider_comes_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    settings = Settings(_env_file=None)
    assert (settings.agent_provider, settings.anthropic_api_key) == ("anthropic", "a-key")


def test_anthropic_without_a_key_fails_at_start_with_a_clear_message() -> None:
    with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY"):
        Settings(_env_file=None, agent_provider="anthropic")


def test_an_unknown_provider_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, agent_provider="other")


# --- clients -------------------------------------------------------------------------------


def test_openrouter_stays_the_default_client(monkeypatch) -> None:
    use_settings(monkeypatch, agent_model="openai/gpt-5-mini")
    client = llm.get_llm()
    assert isinstance(client, ChatOpenAI)
    assert client.model_name == "openai/gpt-5-mini"
    assert client.max_retries == 0


def test_anthropic_builds_a_chat_anthropic_client(monkeypatch) -> None:
    use_settings(monkeypatch, agent_provider="anthropic", anthropic_api_key="a-key",
                 agent_model="claude-sonnet-5-5")
    client = llm.get_llm()
    assert isinstance(client, ChatAnthropic)
    assert client.model == "claude-sonnet-5-5"
    assert client.temperature is None
    assert client.max_retries == 0  # retries are done by the middleware only
    assert client.max_tokens == llm.MAX_OUTPUT_TOKENS
    assert client.anthropic_api_key.get_secret_value() == "a-key"


def test_embeddings_stay_on_openrouter_with_the_anthropic_provider(monkeypatch) -> None:
    use_settings(monkeypatch, agent_provider="anthropic", anthropic_api_key="a-key")
    embeddings = llm.get_embeddings()
    assert isinstance(embeddings, OpenAIEmbeddings)
    assert embeddings.openai_api_base == "https://openrouter.ai/api/v1"
    assert embeddings.openai_api_key.get_secret_value() == "or-key"


def test_switching_to_anthropic_after_the_settings_exist_still_needs_the_key(monkeypatch) -> None:
    settings = use_settings(monkeypatch)  # built with the default provider, no key
    settings.agent_provider = "anthropic"  # what evals/run_cases.py --provider does
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        llm.get_llm()


# --- usage without a cost ------------------------------------------------------------------


def test_an_anthropic_answer_has_tokens_but_no_cost() -> None:
    message = AIMessage(
        content="x",
        usage_metadata={"input_tokens": 120, "output_tokens": 30, "total_tokens": 150},
        response_metadata={"usage": {"input_tokens": 120, "output_tokens": 30}},
    )
    recorder = UsageRecorder()
    recorder.on_chat_model_start({}, [[]])
    recorder.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]))
    usage = recorder.snapshot("spotify", 0.5)
    assert (usage.tokens_in, usage.tokens_out) == (120, 30)
    assert usage.cost_usd is None  # unknown, never estimated


# --- the structured answer: ProviderStrategy for Anthropic, ToolStrategy otherwise --------------


def test_anthropic_answers_with_the_native_format_and_openrouter_with_a_tool() -> None:
    assert isinstance(agent.finding_format("anthropic"), ProviderStrategy)
    assert isinstance(agent.finding_format("openrouter"), ToolStrategy)


def test_the_agents_are_cached_per_provider(monkeypatch) -> None:
    use_settings(monkeypatch, agent_provider="anthropic", anthropic_api_key="a-key",
                 agent_model="claude-sonnet-4-5")
    build = agent._build_check_agent
    assert build(("a.md",), "anthropic") is build(("a.md",), "anthropic")
    assert build(("a.md",), "anthropic") is not build(("a.md",), "x")
    assert agent._build_fixed_agent("anthropic") is not agent._build_fixed_agent("x")


@pytest.mark.parametrize("retrieval", ["agent", "fixed"])
async def test_the_anthropic_request_has_no_forced_tool_choice(monkeypatch, retrieval) -> None:
    """The bug: ToolStrategy sent tool_choice "any", which some Claude models reject (400)."""
    settings = use_settings(monkeypatch, agent_provider="anthropic", anthropic_api_key="a-key",
                            agent_model="claude-sonnet-4-5", retrieval_mode=retrieval)
    monkeypatch.setattr(agent, "get_settings", lambda: settings)
    sent: list[dict] = []
    build = ChatAnthropic._get_request_payload

    def record(self, *args, **kwargs):
        sent.append(build(self, *args, **kwargs))
        raise RuntimeError("stop before any network call")

    monkeypatch.setattr(ChatAnthropic, "_get_request_payload", record)
    if retrieval == "agent":
        built = agent._build_check_agent(("spotify.md",), "anthropic")
    else:
        built = agent._build_fixed_agent("anthropic")
    with pytest.raises(RuntimeError, match="stop before"):
        await built.ainvoke({"messages": [("user", "check")]})
    payload = sent[0]
    assert "tool_choice" not in payload
    assert payload["output_config"]["format"]["type"] == "json_schema"
    assert [t["name"] for t in payload.get("tools", [])] == (
        ["search_policy"] if retrieval == "agent" else []
    )
