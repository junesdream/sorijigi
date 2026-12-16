"""The only place that creates model clients (LLMs, embeddings and the local reranker)."""

import threading
import time
from dataclasses import dataclass
from functools import lru_cache

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import SecretStr

from music_rights_agent.config import get_settings
from music_rights_agent.rag import constants as rag_constants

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


@lru_cache
def get_ragas_judge_llm() -> ChatAnthropic:
    """The RAGAS judge (evals/ragas_eval.py): the Anthropic API directly, whatever the agent
    provider is, so every variant is judged by the same model. Anthropic reports tokens but no
    cost; the usage recorder counts the tokens and the eval keeps them apart from OpenRouter."""
    settings = get_settings()
    settings.require_anthropic_key()
    return ChatAnthropic(
        model=settings.ragas_judge_model,
        api_key=SecretStr(settings.anthropic_api_key),
        temperature=0,
        max_retries=2,
        max_tokens=MAX_OUTPUT_TOKENS,
    )


@lru_cache
def get_rewrite_llm() -> ChatOpenAI:
    """The query rewriter of REWRITE=llm (rag/rewrite.py). Plain client: a failed rewrite falls
    back to the original query, so the SDK's own retries are enough."""
    settings = get_settings()
    return ChatOpenAI(
        model=settings.rewrite_model,
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key,
        temperature=0,
        max_retries=2,
        extra_body={"usage": {"include": True}},
    )


@dataclass
class RerankScores:
    scores: list[float]  # 0..1, higher = the text answers the query better
    longer_than_max: int  # pairs that were cut at the model's maximum length


class LocalCrossEncoder:
    """The cross-encoder of RERANK=cross, run locally with transformers and torch (optional
    extra: uv sync --extra rerank). The weights are loaded at the first call, not at startup:
    the pinned safetensors revision of rag/constants.py, nothing else."""

    def __init__(self, model_id: str, revision: str, max_length: int, batch_size: int) -> None:
        self.model_id, self.revision = model_id, revision
        self.max_length, self.batch_size = max_length, batch_size
        self.load_seconds: float | None = None  # the cold start, known after the first call
        self._lock = threading.Lock()
        self._loaded: tuple | None = None

    def _load(self) -> tuple:
        with self._lock:
            if self._loaded is None:
                try:
                    import torch
                    from transformers import AutoModelForSequenceClassification, AutoTokenizer
                except ImportError as exc:
                    raise RuntimeError(
                        "RERANK=cross needs the optional extra: uv sync --extra rerank"
                    ) from exc
                start = time.perf_counter()
                tokenizer = AutoTokenizer.from_pretrained(self.model_id, revision=self.revision)
                model = AutoModelForSequenceClassification.from_pretrained(
                    self.model_id, revision=self.revision, use_safetensors=True
                )
                model.eval()
                self.load_seconds = time.perf_counter() - start
                self._loaded = (torch, tokenizer, model)
            return self._loaded

    def score(self, query: str, texts: list[str]) -> RerankScores:
        """One score per text for this query, in the order of `texts`."""
        if not texts:
            return RerankScores([], 0)
        torch, tokenizer, model = self._load()
        queries = [query] * len(texts)
        lengths = tokenizer(queries, texts, truncation=False)["input_ids"]
        longer = sum(1 for ids in lengths if len(ids) > self.max_length)
        scores: list[float] = []
        with torch.inference_mode():
            for i in range(0, len(texts), self.batch_size):
                batch = tokenizer(
                    queries[i : i + self.batch_size], texts[i : i + self.batch_size],
                    padding=True, truncation=True, max_length=self.max_length,
                    return_tensors="pt",
                )
                logits = model(**batch).logits.view(-1)
                scores += torch.sigmoid(logits.float()).tolist()
        return RerankScores(scores, longer)


@lru_cache
def get_reranker() -> LocalCrossEncoder:
    """The reranker of RERANK=cross. Creating it loads nothing."""
    return LocalCrossEncoder(
        rag_constants.RERANK_MODEL_ID, rag_constants.RERANK_REVISION,
        rag_constants.RERANK_MAX_LENGTH, rag_constants.RERANK_BATCH_SIZE,
    )
