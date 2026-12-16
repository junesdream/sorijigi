"""Application settings loaded from environment variables and .env."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from music_rights_agent.rag.constants import RERANK_MODEL_ID, RERANKERS

ENV_FILE = ".env"  # relative to the working directory (backend/ when started from there)


ANTHROPIC_KEY_PLACEHOLDER = "sk-ant-your-key-here"  # the value in .env.example


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    cors_origins: str = "http://localhost:3000"  # comma-separated list of allowed origins
    access_code: str = ""  # shared code for /runs (X-Access-Code); at least 12 characters
    auth_disabled: bool = False  # AUTH_DISABLED=true: no code at all; only with an empty code
    rate_limit_runs: str = "5/hour"  # POST /runs per client IP (slowapi syntax)
    rate_limit_api: str = "30/minute"  # every /runs request per client IP, wrong codes included
    rate_limit_audio: str = "10/hour"  # POST /runs/{id}/audio per client IP
    rate_limit_catalogs: str = "2/hour"  # POST /catalogs per client IP (up to 20 runs each)
    rate_limit_policy_checks: str = "2/hour"  # POST /policy-checks per client IP (fetches pages)
    daily_budget_usd: float = 2.0  # POST /runs is refused once today's (UTC) runs cost this much
    # Total for all runs of one catalog: its tracks that have not started are refused once the
    # catalog's runs cost this much (on top of MAX_COST_USD per run and the daily budget).
    catalog_budget_usd: float = 1.0
    policy_fetch_timeout_s: float = 10  # per request of the policy watcher
    # off: no audio. light: optional upload; duration, format and tags are read with mutagen
    # (core install), no similarity. full: CLAP similarity against the licensed references
    # (needs the `audio` extra, local use only). off and light never load torch.
    audio_mode: Literal["off", "light", "full"] = "off"
    audio_max_bytes: int = 20 * 1024 * 1024  # upload size limit (light and full)
    audio_min_seconds: float = 10  # full mode: shorter uploads are rejected
    audio_max_seconds: float = 600  # full mode: longer uploads are rejected
    # Score bands of the audio hint (top-1 score shown with two decimals): high >= audio_band_high,
    # low < audio_band_low, medium in between. Measured in docs/evaluation/audio_eval.md.
    audio_band_high: float = 0.90
    audio_band_low: float = 0.50
    data_dir: Path = Path("./data")
    embedding_model: str = "openai/text-embedding-3-small"
    agent_model: str = "openai/gpt-5-mini"
    # openrouter: the agent model is an OpenRouter id (the live app always uses this).
    # anthropic: evals only; the agent model is then an Anthropic id (e.g. claude-sonnet-5-5) and
    # the calls go straight to the Anthropic API. Embeddings and the judge stay on OpenRouter.
    agent_provider: Literal["openrouter", "anthropic"] = "openrouter"
    anthropic_api_key: str = ""
    # Judge of evals/judge.py (not the agent's model family, so it does not grade its own style).
    judge_model: str = "anthropic/claude-sonnet-5.5"
    # The RAGAS judge (evals/ragas_eval.py): the Anthropic API directly (ANTHROPIC_API_KEY), the
    # same model for every variant so scores stay comparable; recorded in the run manifest.
    ragas_judge_model: str = "claude-haiku-5-5"
    # agent: the model writes its own search queries (search_policy tool). fixed: code runs two
    # fixed queries per check and puts the chunks in the prompt (one call, no tool). P8.4.
    retrieval_mode: Literal["agent", "fixed"] = "agent"
    # Retrieval experiment (docs/evaluation/retrieval_experiment_plan.md). The defaults are the
    # baseline and the live behaviour: no rewrite, no rerank, one chunk per "##" section in the
    # collection `policies`. Every other chunking has its own collection (`policies__<name>`).
    # rerank=cross: top-20 candidates, scored by a local cross-encoder (rag/rerank.py, lazy load).
    # rewrite=llm: one LLM call rewrites each search query (rag/rewrite.py, REWRITE_MODEL).
    rerank: Literal["off", "cross"] = "off"
    rewrite: Literal["off", "llm"] = "off"
    chunking: Literal["section", "overlap", "heading", "semantic"] = "section"
    rewrite_model: str = "openai/gpt-5-mini"
    rerank_model: str = RERANK_MODEL_ID  # a key of rag.constants.RERANKERS (pinned revisions)
    # Execution limits (per check node unless noted)
    max_cost_usd: float = 0.25  # per run: no further platform is checked once this is reached
    model_call_limit: int = 8
    tool_call_limit: int = 6  # search_policy calls
    # Per attempt of a check. One structured answer takes 25-60 s (docs/design/observability.md).
    node_timeout_s: float = 120
    recursion_limit: int = 40  # LangGraph steps per graph run
    max_retries: int = 2  # retries of ONE model/tool call after a transient error
    retry_initial_delay_s: float = 1.0  # first backoff delay; doubles with every retry

    @field_validator("rerank_model")
    @classmethod
    def _known_reranker(cls, value: str) -> str:
        if value not in RERANKERS:
            raise ValueError(f"RERANK_MODEL must be one of {sorted(RERANKERS)}, not {value!r}")
        return value

    @model_validator(mode="after")
    def _bands_in_order(self) -> "Settings":
        if self.audio_band_low > self.audio_band_high:
            raise ValueError("AUDIO_BAND_LOW must not be greater than AUDIO_BAND_HIGH")
        return self

    @model_validator(mode="after")
    def _provider_has_its_key(self) -> "Settings":
        self.require_provider_key()
        return self

    def require_provider_key(self) -> None:
        """Fail early and clearly: AGENT_PROVIDER=anthropic needs ANTHROPIC_API_KEY.

        Also called by llm.get_llm(), because an eval script may switch the provider after the
        settings were built (assignment does not run the validators)."""
        if self.agent_provider == "anthropic" and not self.has_anthropic_key:
            raise ValueError("AGENT_PROVIDER=anthropic needs ANTHROPIC_API_KEY to be set")

    def require_anthropic_key(self) -> None:
        """For callers that use the Anthropic API whatever AGENT_PROVIDER says (RAGAS judge)."""
        if not self.has_anthropic_key:
            raise ValueError("this needs ANTHROPIC_API_KEY to be set (backend/.env)")

    @property
    def has_anthropic_key(self) -> bool:
        """False for an empty key and for the placeholder copied from .env.example."""
        return bool(self.anthropic_api_key) and self.anthropic_api_key != ANTHROPIC_KEY_PLACEHOLDER

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def audio_refs_dir(self) -> Path:
        return self.data_dir / "audio_refs"

    @property
    def policies_dir(self) -> Path:
        return self.data_dir / "policies"

    @property
    def checkpoint_db(self) -> Path:
        return self.data_dir / "app.db"


def export_langsmith_env(env_file: str | Path = ENV_FILE) -> None:
    """Copy the LANGSMITH_* entries of the .env file into os.environ (empty values are skipped).

    Settings reads the file into itself only, but LangChain and LangSmith read os.environ for the
    tracing switch, key and project. A variable that is already set wins (like load_dotenv with
    override=False). Only this prefix is exported: the rest of the file (ACCESS_CODE, DATA_DIR,
    ...) would otherwise override the defaults of every `Settings(_env_file=None)` in the tests.
    """
    for key, value in dotenv_values(env_file).items():
        if key.startswith("LANGSMITH_") and value:
            os.environ.setdefault(key, value)


export_langsmith_env()  # once, when the settings module is first imported


@lru_cache
def get_settings() -> Settings:
    return Settings()
