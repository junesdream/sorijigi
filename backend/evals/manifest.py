"""Builds the run manifest of an experiment run (plan section 7). Reads the code state, the
environment, the settings and the index; calls no model."""

import hashlib
import os
import platform
import resource
import subprocess
import sys
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

from stats import percentile

from music_rights_agent.config import Settings, get_settings
from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT, FIXED_SYSTEM_PROMPT
from music_rights_agent.rag import constants as rag_constants
from music_rights_agent.rag.chunking import chunk_stats, chunking_signature
from music_rights_agent.rag.ingest import load_chunks, policies_hash
from music_rights_agent.rag.retriever import K_PER_SOURCE, K_SINGLE_SOURCE
from music_rights_agent.rag.rewrite import prompt_sha256
from music_rights_agent.rag.store import collection_name, get_client
from music_rights_agent.schemas.experiment import (
    AgentInfo,
    CodeInfo,
    EnvInfo,
    FileRef,
    IndexInfo,
    RerankerInfo,
    RetrievalInfo,
    RewriterInfo,
    RunManifest,
    StageStats,
)

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
PLAN = REPO / "docs" / "evaluation" / "retrieval_experiment_plan.md"
PACKAGES = (
    "chromadb", "langchain", "langchain-core", "langchain-chroma", "langchain-openai",
    "langchain-text-splitters", "langgraph", "pydantic", "torch", "transformers",
    "langchain-experimental", "langchain-anthropic", "ragas",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_ref(path: Path) -> FileRef:
    resolved = path.resolve()
    try:
        shown = str(resolved.relative_to(REPO))
    except ValueError:
        shown = str(resolved)
    return FileRef(path=shown, sha256=sha256_file(resolved))


def git(*args: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", *args], cwd=REPO, capture_output=True, text=True, timeout=20, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip()


def code_info() -> CodeInfo:
    status = git("status", "--porcelain")
    dirty = None if status is None else bool(status)
    diff = git("diff", "HEAD") if dirty else None
    lock = BACKEND / "uv.lock"
    versions = {}
    for name in PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return CodeInfo(
        commit=git("rev-parse", "HEAD"), branch=git("rev-parse", "--abbrev-ref", "HEAD"),
        dirty=dirty, diff_sha256=hashlib.sha256(diff.encode()).hexdigest() if diff else None,
        uv_lock_sha256=sha256_file(lock) if lock.exists() else None,
        python=sys.version.split()[0], packages=versions,
    )


def env_info(idle: bool | None = None) -> EnvInfo:
    try:
        ram = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1024**3
    except (ValueError, OSError, AttributeError):
        ram = None
    return EnvInfo(
        os=platform.platform(), machine=platform.machine(), cpu_count=os.cpu_count(),
        ram_gb=round(ram, 1) if ram else None, idle_machine=idle,
    )


def variant_id(settings: Settings) -> str:
    parts = []
    if settings.rerank == "cross":
        short = rag_constants.RERANKERS[settings.rerank_model].short
        parts.append("rerank" if settings.rerank_model == rag_constants.RERANK_MODEL_ID
                     else f"rerank-{short}")
    if settings.rewrite == "llm":
        parts.append("rewrite")
    if settings.chunking != "section":
        parts.append(f"chunk-{settings.chunking}")
    return "+".join(parts) or "base"


def new_run_id(variant: str, stage: str) -> str:
    return f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{variant}-{stage}"


def stage_stats(values_ms: list[float]) -> StageStats:
    return StageStats(n=len(values_ms), p50_ms=round(percentile(values_ms, 50), 2),
                      p95_ms=round(percentile(values_ms, 95), 2))


def retrieval_info(modes: list[str]) -> RetrievalInfo:
    s = get_settings()
    return RetrievalInfo(
        modes=modes, candidate_depth=rag_constants.CANDIDATE_DEPTH,
        k_single_source=K_SINGLE_SOURCE, k_per_source=K_PER_SOURCE,
        retrieval_mode=s.retrieval_mode, rerank=s.rerank, rewrite=s.rewrite,
    )


def reranker_info(
    cold_start: float | None = None, pairs: int | None = None, longer: int | None = None,
    encoder=None,
) -> RerankerInfo | None:
    """`encoder`: the LocalCrossEncoder that did the scoring (its device and dtype are only known
    once it has run)."""
    settings = get_settings()
    if settings.rerank != "cross":
        return None
    pinned = rag_constants.RERANKERS[settings.rerank_model]
    return RerankerInfo(
        model_id=settings.rerank_model, revision=pinned.revision,
        trust_remote_code=pinned.trust_remote_code,
        max_length=rag_constants.RERANK_MAX_LENGTH, batch_size=rag_constants.RERANK_BATCH_SIZE,
        cold_start_seconds=cold_start, pairs_scored=pairs, pairs_longer_than_max=longer,
        device=getattr(encoder, "device", None), dtype=getattr(encoder, "dtype", None),
        device_fallback=getattr(encoder, "fallback", None),
    )


def rewriter_info(
    cache: Path | None, calls: int | None, cached: int | None, tokens: tuple[int, int] | None,
    failures: int | None,
) -> RewriterInfo | None:
    settings = get_settings()
    if settings.rewrite != "llm":
        return None
    return RewriterInfo(
        model=settings.rewrite_model, prompt_sha256=prompt_sha256(),
        cache=file_ref(cache) if cache and cache.exists() else None,
        calls=calls, cached=cached, tokens_in=tokens[0] if tokens else None,
        tokens_out=tokens[1] if tokens else None, failures=failures,
    )


def agent_info(concurrency: int, runs: int) -> AgentInfo:
    s = get_settings()
    prompts = hashlib.sha256((CHECK_SYSTEM_PROMPT + "\n--\n" + FIXED_SYSTEM_PROMPT).encode())
    return AgentInfo(
        model=s.agent_model, provider=s.agent_provider,
        temperature=0.0 if s.agent_provider == "openrouter" else None,
        prompt_sha256=prompts.hexdigest(),
        limits={"max_cost_usd": s.max_cost_usd, "model_call_limit": s.model_call_limit,
                "tool_call_limit": s.tool_call_limit, "node_timeout_s": s.node_timeout_s,
                "max_retries": s.max_retries},
        concurrency=concurrency, runs=runs,
    )


def build_seconds_of(result) -> float | None:
    """Seconds the run's `build_index()` took; None when the index was already up to date (a
    build that did not happen has no time, 0.0 would claim it was instant)."""
    return result.build_seconds if result.rebuilt else None


def index_info(build_seconds: float | None = None) -> IndexInfo | None:
    """The collection of the CHUNKING setting, read as it is stored (None: it does not exist)."""
    s = get_settings()
    name = collection_name()
    current = policies_hash(s.policies_dir, s.embedding_model, s.chunking)
    try:
        collection = get_client().get_collection(name)
    except Exception:  # chromadb raises NotFoundError / a ValueError, depending on the version
        return None
    stored = collection.get(include=["documents", "metadatas"])
    from langchain_core.documents import Document

    docs = [Document(page_content=t, metadata=m or {})
            for t, m in zip(stored["documents"] or [], stored["metadatas"] or [], strict=True)]
    baseline = {(d.metadata["file"], d.metadata["section"]) for d in load_chunks(s.policies_dir)}
    return IndexInfo(
        collection=name, chunking=s.chunking, chunker=chunking_signature(s.chunking),
        embedding_model=s.embedding_model, corpus_hash=current,
        stored_hash=(collection.metadata or {}).get("policies_hash"), chunk_count=len(docs),
        chunk_stats=chunk_stats(docs, baseline), build_seconds=build_seconds,
    )


def peak_rss_mb() -> float:
    """Peak memory of this process (ru_maxrss is bytes on macOS, kilobytes on Linux)."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024**2 if sys.platform == "darwin" else 1024), 1)


def write_manifest(directory: Path, manifest: RunManifest) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "manifest.json"
    path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def plan_ref() -> FileRef | None:
    return file_ref(PLAN) if PLAN.exists() else None
