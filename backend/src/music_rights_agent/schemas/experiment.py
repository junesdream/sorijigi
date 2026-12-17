"""The run manifest of the retrieval experiment and the retrieved-chunk log of an end-to-end run.

One `manifest.json` per run (docs/evaluation/retrieval_experiment_plan.md, section 7); the result
files it points to are named with their SHA-256. A value that was not measured is None, never
estimated."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from music_rights_agent.schemas.retrieval import SearchTrace

MANIFEST_VERSION = 1


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileRef(Strict):
    path: str
    sha256: str


class CodeInfo(Strict):
    commit: str | None
    branch: str | None
    dirty: bool | None
    diff_sha256: str | None = None  # of `git diff HEAD` when the tree is dirty
    uv_lock_sha256: str | None = None
    python: str
    packages: dict[str, str] = Field(default_factory=dict)


class DatasetInfo(Strict):
    id: str
    path: str
    sha256: str
    n: int
    label_status: dict[str, int] | None = None  # e2e cases: draft / confirmed counts
    frozen: bool | None = None  # a held-out set: its hash matched the freeze file


class IndexInfo(Strict):
    collection: str
    chunking: str
    chunker: str  # the chunker settings as text (empty for the baseline)
    embedding_model: str
    distance: str = "cosine"
    corpus_hash: str  # policies_hash: policy files + embedding model + chunker settings
    stored_hash: str | None = None  # what the collection says it was built from
    chunk_count: int | None = None
    chunk_stats: dict[str, float | int] | None = None
    build_seconds: float | None = None


class RetrievalInfo(Strict):
    modes: list[str]  # filtered / unfiltered, or "agent" / "fixed" for an end-to-end run
    candidate_depth: int
    k_single_source: int
    k_per_source: int
    retrieval_mode: str
    rerank: str
    rewrite: str


class RerankerInfo(Strict):
    model_id: str
    revision: str
    weights_format: str = "safetensors"
    trust_remote_code: bool = False  # the model's own Python code ran at load (pinned commit)
    max_length: int
    batch_size: int
    device: str | None = None  # "mps" or "cpu"; None = the model was never loaded
    dtype: str | None = None  # "float16" on MPS, "float32" on the CPU
    device_fallback: str | None = None  # why scoring moved from MPS to the CPU, if it did
    cold_start_seconds: float | None = None
    pairs_scored: int | None = None
    pairs_longer_than_max: int | None = None


class RewriterInfo(Strict):
    model: str
    provider: str = "openrouter"
    temperature: float = 0.0
    prompt_sha256: str
    cache: FileRef | None = None
    calls: int | None = None
    cached: int | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    failures: int | None = None


class AgentInfo(Strict):
    model: str
    provider: str
    temperature: float | None
    prompt_sha256: str | None
    limits: dict[str, float | int]
    concurrency: int | None = None
    runs: int | None = None


class JudgeInfo(Strict):
    """The RAGAS judge of a `ragas` run: the Anthropic API directly, the same model for every
    variant. Its usage is kept apart from OpenRouter's `cost`: Anthropic reports tokens, not a
    cost, so `cost_usd` is only set when the per-million prices were given (and says so)."""

    provider: str = "anthropic"
    model: str
    temperature: float | None = None  # not sent: the API rejects it for this model
    ragas_version: str | None = None
    metrics: list[str]
    samples: int
    scores_missing: int | None = None  # sample x metric cells without a number (judge failed)
    calls: int | None = None  # calls started, failed attempts and retries included; None = unseen
    tokens_in: int | None = None
    tokens_out: int | None = None
    price_per_mtok_in: float | None = None  # given by the operator, never built in
    price_per_mtok_out: float | None = None
    cost_usd: float | None = None
    cost_note: str = ""


class EnvInfo(Strict):
    os: str
    machine: str
    cpu_count: int | None
    ram_gb: float | None
    idle_machine: bool | None = None  # said by the operator (--note), not detected


class StageStats(Strict):
    n: int
    p50_ms: float
    p95_ms: float


class TimingInfo(Strict):
    wall_seconds: float | None = None
    stages: dict[str, StageStats] = Field(default_factory=dict)
    per_check_seconds: StageStats | None = None


class CostInfo(Strict):
    total_usd: float | None = None
    nodes_without_cost: int | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    local_cpu_seconds: float | None = None
    peak_rss_mb: float | None = None
    note: str = ""


class OutcomeInfo(Strict):
    files: list[FileRef] = Field(default_factory=list)
    errors: int = 0
    timeouts: int = 0
    stopped_checks: int = 0


class DecisionInfo(Strict):
    thresholds: dict[str, float | int]
    passed: bool | None
    live_app_ok: bool | None = None
    reasons: list[str] = Field(default_factory=list)


class RunManifest(Strict):
    manifest_version: int = MANIFEST_VERSION
    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    plan: FileRef | None = None
    stage: str  # retrieval, e2e, ragas
    variant: str  # base, rerank, rewrite, chunk-overlap, ...
    baseline_run_id: str | None = None
    note: str | None = None
    code: CodeInfo
    datasets: list[DatasetInfo] = Field(default_factory=list)
    index: IndexInfo | None = None
    retrieval: RetrievalInfo | None = None  # not for a ragas run: it reads a finished run
    reranker: RerankerInfo | None = None
    rewriter: RewriterInfo | None = None
    agent: AgentInfo | None = None
    judge: JudgeInfo | None = None
    env: EnvInfo
    timing: TimingInfo = Field(default_factory=TimingInfo)
    cost: CostInfo = Field(default_factory=CostInfo)
    outcome: OutcomeInfo = Field(default_factory=OutcomeInfo)
    decision: DecisionInfo | None = None


class CheckSearch(Strict):
    """One search of one check of one run."""

    case_id: str
    run: int = Field(ge=1)
    check: str  # license, a platform, or "unknown" when the sources match no node
    trace: SearchTrace


class SearchLog(Strict):
    """The retrieved-chunk log of an end-to-end run (`run_cases.py --search-log`): for every
    check, every search in order with the chunks it returned."""

    variant: str
    chunking: str
    searches: list[CheckSearch]
