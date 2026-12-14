"""The only place that creates model clients (LLMs and embeddings)."""

from functools import lru_cache

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import SecretStr

from music_rights_agent.config import get_settings

MAX_OUTPUT_TOKENS = 8192  # Anthropic requires an explicit limit per answer


@lru_cache
def get_embeddings() -> OpenAIEmbeddings:
    settings = get_settings()
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key,
        # OpenRouter expects raw text, not pre-tokenized arrays.
        check_embedding_ctx_length=False,
    )


@lru_cache
def get_llm() -> BaseChatModel:
    """The agent model. OpenRouter by default; AGENT_PROVIDER=anthropic (evals) calls the
    Anthropic API directly. Anthropic reports tokens but no cost, so the cost stays unknown."""
    settings = get_settings()
    if settings.agent_provider == "anthropic":
        settings.require_provider_key()
        return ChatAnthropic(
            model=settings.agent_model,
            api_key=SecretStr(settings.anthropic_api_key),
            temperature=0,
            # No hidden SDK retries: retries are done once, by the middleware in graph/agent.py.
            max_retries=0,
            # Room for a structured finding with verbatim quotes.
            max_tokens=MAX_OUTPUT_TOKENS,
        )
    return ChatOpenAI(
        model=settings.agent_model,
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key,
        temperature=0,
        # No hidden SDK retries: retries are done once, by the middleware in graph/agent.py.
        max_retries=0,
        # Ask OpenRouter to include token counts and the cost in USD in every response.
        extra_body={"usage": {"include": True}},
    )


@lru_cache
def get_judge_llm() -> ChatOpenAI:
    """The eval judge (evals/judge.py): a different model than the agent. Plain client without
    the agent's retry middleware, so the SDK retries transient errors here."""
    settings = get_settings()
    return ChatOpenAI(
        model=settings.judge_model,
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key,
        temperature=0,
        max_retries=2,
        extra_body={"usage": {"include": True}},
    )
