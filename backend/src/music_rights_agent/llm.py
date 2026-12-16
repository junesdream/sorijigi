"""The only place that creates model clients (LLMs, embeddings and the local reranker)."""

import os
import subprocess
import sys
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
    cost; the usage recorder counts the tokens and the eval keeps them apart from OpenRouter.
    No temperature is set: the API rejects the parameter for the Haiku 5.5 model (HTTP 400)."""
    settings = get_settings()
    settings.require_anthropic_key()
    return ChatAnthropic(
        model=settings.ragas_judge_model,
        api_key=SecretStr(settings.anthropic_api_key),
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


_MPS_PROBE = (
    "import torch; x = torch.randn(4, 8, device='mps', dtype=torch.float16); "
    "print(torch.nn.Linear(8, 8).to('mps', torch.float16)(x).sum().item())"
)


@lru_cache
def mps_usable() -> bool:
    """Does a half-precision linear layer run on this machine's MPS device? Asked in a child
    process: a fault of the Metal backend can abort the whole process with an Objective-C
    exception Python cannot catch (torch 2.15 on macOS 14 does), and then the CPU is used."""
    try:
        run = subprocess.run([sys.executable, "-I", "-c", _MPS_PROBE], capture_output=True,
                             timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return run.returncode == 0


def pick_device(mps_available: bool) -> tuple[str, str]:
    """(device, dtype name) of the reranker: half precision on Apple MPS, float32 on the CPU
    fallback (half precision is slow and poorly supported on CPU)."""
    return ("mps", "float16") if mps_available else ("cpu", "float32")


def position_ids_from_input_ids(input_ids, padding_idx: int, past_key_values_length: int = 0):
    """XLM-R position ids: counted from padding_idx + 1 over the real tokens, padding_idx on the
    padding. The function of transformers 4 (`create_position_ids_from_input_ids`), unchanged."""
    import torch

    mask = input_ids.ne(padding_idx).int()
    counted = (torch.cumsum(mask, dim=1).type_as(mask) + past_key_values_length) * mask
    return counted.long() + padding_idx


def _restore_removed_transformers_helper() -> None:
    """The modelling code of the Jina reranker (pinned commit) imports a helper that
    transformers 5 removed from its XLM-R module; it is put back so that code loads."""
    import transformers.models.xlm_roberta.modeling_xlm_roberta as xlmr

    if not hasattr(xlmr, "create_position_ids_from_input_ids"):
        xlmr.create_position_ids_from_input_ids = position_ids_from_input_ids


class LocalCrossEncoder:
    """The cross-encoder of RERANK=cross, run locally with transformers and torch (optional
    extra: uv sync --extra rerank). The weights are loaded at the first call, not at startup:
    the pinned safetensors revision of rag/constants.py, nothing else. It runs on Apple MPS in
    float16 when there is one, else on the CPU; if the MPS device fails during scoring it moves
    to the CPU once and records why (`fallback`)."""

    def __init__(
        self, model_id: str, revision: str, max_length: int, batch_size: int,
        trust_remote_code: bool = False,
    ) -> None:
        self.model_id, self.revision = model_id, revision
        self.trust_remote_code = trust_remote_code
        self.max_length, self.batch_size = max_length, batch_size
        self.load_seconds: float | None = None  # the cold start, known after the first call
        self.device: str | None = None  # known after the first call
        self.dtype: str | None = None
        self.fallback: str | None = None  # why it left MPS, if it did
        self._lock = threading.Lock()  # loading
        self._score_lock = threading.Lock()  # one device, one batch at a time
        self._loaded: tuple | None = None

    def _load(self) -> tuple:
        with self._lock:
            if self._loaded is None:
                os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")  # before torch loads
                try:
                    import torch
                    from transformers import AutoModelForSequenceClassification, AutoTokenizer
                except ImportError as exc:
                    raise RuntimeError(
                        "RERANK=cross needs the optional extra: uv sync --extra rerank"
                    ) from exc
                if self.trust_remote_code and self.model_id.startswith("jinaai/"):
                    _restore_removed_transformers_helper()
                start = time.perf_counter()
                pinned = {"revision": self.revision, "trust_remote_code": self.trust_remote_code}
                tokenizer = AutoTokenizer.from_pretrained(self.model_id, **pinned)
                model = AutoModelForSequenceClassification.from_pretrained(
                    self.model_id, use_safetensors=True, **pinned
                )
                self.device, self.dtype = pick_device(
                    torch.backends.mps.is_available() and mps_usable()
                )
                model.to(device=self.device, dtype=getattr(torch, self.dtype))
                model.eval()
                self.load_seconds = time.perf_counter() - start
                self._loaded = (torch, tokenizer, model)
            return self._loaded

    def _run(self, torch, tokenizer, model, query: str, texts: list[str], order: list[int]):
        """Scores in the order of `texts`; the pairs go through in batches of similar length, so
        a batch is not padded to its one long outlier."""
        scores = [0.0] * len(texts)
        with torch.inference_mode():
            for i in range(0, len(order), self.batch_size):
                batch_ids = order[i : i + self.batch_size]
                batch = tokenizer(
                    [query] * len(batch_ids), [texts[j] for j in batch_ids],
                    padding=True, truncation=True, max_length=self.max_length,
                    return_tensors="pt",
                )
                batch = {k: v.to(self.device) for k, v in batch.items()}
                probs = torch.sigmoid(model(**batch).logits.view(-1).float()).tolist()
                for j, value in zip(batch_ids, probs, strict=True):
                    scores[j] = value
        return scores

    def score(self, query: str, texts: list[str]) -> RerankScores:
        """One score per text for this query, in the order of `texts`."""
        if not texts:
            return RerankScores([], 0)
        torch, tokenizer, model = self._load()
        lengths = [len(ids) for ids in tokenizer([query] * len(texts), texts,
                                                  truncation=False)["input_ids"]]
        longer = sum(1 for n in lengths if n > self.max_length)
        order = sorted(range(len(texts)), key=lambda j: lengths[j])
        with self._score_lock:
            try:
                scores = self._run(torch, tokenizer, model, query, texts, order)
            except RuntimeError as exc:  # an operation or the memory of the MPS device failed
                if self.device != "mps":
                    raise
                self.fallback = f"{type(exc).__name__}: {str(exc)[:200]}"
                model.to(device="cpu", dtype=torch.float32)
                self.device, self.dtype = "cpu", "float32"
                scores = self._run(torch, tokenizer, model, query, texts, order)
        return RerankScores(scores, longer)


@lru_cache
def _reranker(model_id: str) -> LocalCrossEncoder:
    pinned = rag_constants.RERANKERS[model_id]
    return LocalCrossEncoder(
        model_id, pinned.revision, rag_constants.RERANK_MAX_LENGTH,
        rag_constants.RERANK_BATCH_SIZE, pinned.trust_remote_code,
    )


def get_reranker() -> LocalCrossEncoder:
    """The reranker of RERANK=cross (RERANK_MODEL). Creating it loads nothing."""
    return _reranker(get_settings().rerank_model)
