"""Application settings loaded from environment variables and .env."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from music_rights_agent.rag.constants import RERANK_MODEL_ID, RERANKERS

ENV_FILE = ".env"  # relative to the working directory (backend/ when started from there)


ANTHROPIC_KEY_PLACEHOLDER = "sk-ant-your-key-here"  # the value in .env.example


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    cors_origins: str = "http://localhost:3000"  # comma-separated list of allowed origins
    # AUTH_DISABLED=true: no login, everyone is the demo owner (local development only; ignored
    # when AUTH_SECRET is set). Sign-up is open (email + password, no invite code): the cost is
    # held by the per-IP sign-up limit and the per-user and service daily budgets.
    auth_disabled: bool = False
    # Signs the session JWT (HS256); at least 32 characters, required unless AUTH_DISABLED.
    auth_secret: str = ""
    auth_session_hours: int = 168  # how long a login (the JWT in the cookie) is valid
    # The session cookie is httpOnly. Locally (same site) lax and not secure works over http. When
    # the frontend and the API are on different sites (Vercel and Railway) the cookie must be
    # SameSite=None and Secure: AUTH_COOKIE_SAMESITE=none AUTH_COOKIE_SECURE=true.
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_cookie_secure: bool = False
    rate_limit_login: str = "10/minute"  # POST /auth/login per client IP (slowapi syntax)
    rate_limit_register: str = "5/hour"  # POST /auth/register per client IP, wrong codes included
    # The next four are per signed-in user (the client IP is only the fallback of the key).
    rate_limit_runs: str = "5/hour"  # POST /runs per user (slowapi syntax)
    rate_limit_api: str = "30/minute"  # every request per client IP, before the login is checked
    rate_limit_audio: str = "10/hour"  # POST /runs/{id}/audio per user
    rate_limit_catalogs: str = "2/hour"  # POST /catalogs per user (up to 20 runs each)
    rate_limit_policy_checks: str = "2/hour"  # POST /policy-checks per user (fetches pages)
    daily_budget_usd: float = 2.0  # all users together: refused once today's (UTC) runs cost this
    # One user's share of the day (UTC): their runs, catalogs and upload packs together.
    user_daily_budget_usd: float = 0.5
    # Total for all runs of one catalog: its tracks that have not started are refused once the
    # catalog's runs cost this much (on top of MAX_COST_USD per run and the daily budget).
    catalog_budget_usd: float = 1.0
    # Runs older than this many days are deleted with their checkpoints by the retention command
    # (storage/retention.py, docs/design/security.md#retention). At least 1: the daily budgets
    # sum today's runs.
    run_retention_days: int = Field(90, ge=1)
    policy_fetch_timeout_s: float = 10  # per request of the policy watcher
    # off: no audio. light: optional upload; duration, format and tags are read with mutagen
    # (core install), no similarity. full: CLAP similarity against the licensed references
    # (needs the `audio` extra, local use only). check: the job API (POST /runs/{id}/audio-jobs),
    # stages A (AcoustID, flagged), B (landmarks) and G (CLAP) in a worker; local for now
    # (docs/design/audio_job_api.md). off and light never load torch.
    audio_mode: Literal["off", "light", "full", "check"] = "off"
    audio_max_bytes: int = 20 * 1024 * 1024  # upload size limit (light and full)
    audio_min_seconds: float = 10  # full mode: shorter uploads are rejected
    audio_max_seconds: float = 600  # full mode: longer uploads are rejected
    # Score bands of the audio hint (top-1 score shown with two decimals): high >= audio_band_high,
    # low < audio_band_low, medium in between. Measured in docs/evaluation/audio_eval.md.
    audio_band_high: float = 0.90
    audio_band_low: float = 0.50
    # Stages that depend on a non-commercial licence or service (docs/design/audio_licences.md):
    # off unless this is set. Stage A (AcoustID) also needs the key (the application key of the
    # AcoustID web service, https://acoustid.org/new-application) and the `fpcalc` binary.
    audio_noncommercial: bool = False
    acoustid_api_key: str = ""
    # Stage A2: a commercial recognition service (off by default; paid per request). audd: AudD's
    # standard endpoint with AUDD_API_TOKEN. Unlike stage A it sends audio, three 12 s excerpts of
    # the upload, to that service (docs/evaluation/audio_recognition_apis.md).
    audio_recognition: Literal["off", "audd"] = "off"
    audd_api_token: SecretStr = SecretStr("")
    # Where the SONICS detector (stage F) and Demucs (stage C) run: auto = CUDA, else Apple MPS if
    # its probe passes, else CPU. An operation the device lacks falls back to the CPU
    # (audio/detector.py, audio/stems.py).
    audio_device: Literal["auto", "cpu", "mps", "cuda"] = "auto"
    # Whether the check offers stage C (Demucs stems; it also needs AUDIO_NONCOMMERCIAL). auto: only
    # where the split runs on a GPU (CUDA or MPS): 10 to 15 s against about a minute on the CPU
    # (docs/evaluation/audio_device.md). on: always. off: never.
    audio_stems: Literal["auto", "on", "off"] = "auto"
    # Stage F, the SONICS detector, has its own switch (default off) on top of the flag above: it
    # missed 98 % of Suno tracks in the measured format (docs/evaluation/audio_detector.md).
    audio_detector: bool = False
    # Stage D (cover and harmony, Essentia: AGPL) has its own switch too, off: on the frozen
    # synthetic covers it missed its false-alarm bar (docs/evaluation/audio_cover.md). It also
    # needs AUDIO_NONCOMMERCIAL and the index of scripts/cover_index.py. AUDIO_COVER_MELODY adds
    # the melody line (Basic Pitch) to its scores; it found no cover and added false alarms.
    audio_cover: bool = False
    audio_cover_melody: bool = False
    # Where AUDIO_MODE=check runs its stages. local: in this process. modal: on a Modal Server
    # (audio/modal_worker.py, docs/design/deploy_plan.md): the audio is sent there over https and
    # not stored. MODAL_AUDIO_URL is `modal.Server.get_url()` of the deployed Server,
    # MODAL_AUDIO_TOKEN a Modal proxy auth token (`wk-...ws-...`), MODAL_AUDIO_STAGES the stages
    # the Server is deployed to run (the same list as its own settings), MODAL_COLD_START_S how
    # long a request waits for a container that is still starting (Servers do not queue).
    audio_worker: Literal["local", "modal"] = "local"
    modal_audio_url: str = ""
    modal_audio_token: SecretStr = SecretStr("")
    modal_audio_stages: str = "B,G"
    modal_cold_start_s: float = Field(120, gt=0)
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
    def _none_cookie_is_secure(self) -> "Settings":
        if self.auth_cookie_samesite == "none" and not self.auth_cookie_secure:
            raise ValueError("AUTH_COOKIE_SAMESITE=none needs AUTH_COOKIE_SECURE=true")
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
    def auth_off(self) -> bool:
        """No login at all: AUTH_DISABLED with an empty AUTH_SECRET (a secret that is set always
        wins, so a flag that was left behind cannot switch the login off)."""
        return self.auth_disabled and not self.auth_secret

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
    def audio_style_dir(self) -> Path:
        return self.data_dir / "audio_style"  # scripts/style_refs.py build (stage G)

    @property
    def audio_cover_dir(self) -> Path:
        return self.data_dir / "audio_cover"  # scripts/cover_index.py build

    @property
    def audio_landmark_dir(self) -> Path:
        return self.data_dir / "audio_landmark"  # scripts/landmark_index.py build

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
    override=False). Only this prefix is exported: the rest of the file (AUTH_SECRET, DATA_DIR,
    ...) would otherwise override the defaults of every `Settings(_env_file=None)` in the tests.
    """
    for key, value in dotenv_values(env_file).items():
        if key.startswith("LANGSMITH_") and value:
            os.environ.setdefault(key, value)


export_langsmith_env()  # once, when the settings module is first imported


@lru_cache
def get_settings() -> Settings:
    return Settings()
