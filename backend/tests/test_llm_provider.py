"""AGENT_PROVIDER: the agent model may call the Anthropic API directly (evals only). No network."""

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import ValidationError

from music_rights_agent import llm
from music_rights_agent.config import Settings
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
    assert client.temperature == 0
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
