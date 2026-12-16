"""REWRITE=llm: one LLM call rewrites a search query into the wording the policies use.

The prompt gets the query and the ids of the sources that are searched, nothing else: no section
names, no labels, no policy text. It is frozen with the code and hashed into the run manifest
(`prompt_sha256`). A failed or empty answer falls back to the original query and says so in the
record, so a check never stops because of a rewrite.

The eval keeps the rewrites in a `RewriteCache` file: a second scoring of the same questions
makes no call and costs nothing.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict

from music_rights_agent.config import get_settings
from music_rights_agent.llm import get_rewrite_llm
from music_rights_agent.schemas.retrieval import RewriteRecord

REWRITE_SYSTEM_PROMPT = (
    "You rewrite one search query for a collection of platform and AI-tool policy documents "
    "(terms of service, help pages, press notes). Rewrite it in the wording such a document "
    "uses: replace everyday phrases by the terms a policy uses. Keep every name (platform, tool, "
    "product, programme) as it is. Add no fact, and no platform or tool that is not in the query "
    "or in the list of sources. Answer with the rewritten query only: one line, at most 40 words."
)
MAX_ERROR_CHARS = 200


def prompt_sha256() -> str:
    return hashlib.sha256(REWRITE_SYSTEM_PROMPT.encode()).hexdigest()


@dataclass
class Rewrite:
    text: str
    record: RewriteRecord


class CachedRewrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float | None = None


class RewriteCacheFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    prompt_sha256: str
    entries: dict[str, CachedRewrite] = {}


class RewriteCache:
    """Rewrites by (sources, query), valid for one model and one prompt (else it starts empty)."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.model = get_settings().rewrite_model
        self.entries: dict[str, CachedRewrite] = {}
        if path is not None and path.exists():
            stored = RewriteCacheFile.model_validate_json(path.read_text(encoding="utf-8"))
            if stored.model == self.model and stored.prompt_sha256 == prompt_sha256():
                self.entries = stored.entries

    @staticmethod
    def key(query: str, sources: list[str] | None) -> str:
        return "|".join(sources or ["*"]) + "\n" + query

    def save(self) -> None:
        if self.path is None:
            return
        data = RewriteCacheFile(
            model=self.model, prompt_sha256=prompt_sha256(), entries=self.entries
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(data.model_dump_json(indent=1) + "\n", encoding="utf-8")


def _usage(message: AIMessage) -> tuple[int, int, float | None]:
    raw = message.response_metadata.get("token_usage") or {}
    meta = message.usage_metadata or {}
    cost = raw.get("cost")
    return (
        int(meta.get("input_tokens", raw.get("prompt_tokens", 0)) or 0),
        int(meta.get("output_tokens", raw.get("completion_tokens", 0)) or 0),
        float(cost) if isinstance(cost, int | float) and not isinstance(cost, bool) else None,
    )


def _one_line(content: object) -> str:
    text = content if isinstance(content, str) else ""
    lines = [line.strip().strip('"').strip() for line in text.splitlines() if line.strip()]
    return lines[0] if lines else ""


class Rewriter:
    def __init__(self, cache: RewriteCache | None = None) -> None:
        self.cache = cache

    def __call__(self, query: str, sources: list[str] | None) -> Rewrite:
        model = get_settings().rewrite_model
        key = RewriteCache.key(query, sources)
        if self.cache is not None and key in self.cache.entries:
            hit = self.cache.entries[key]
            record = RewriteRecord(
                model=model, tokens_in=hit.tokens_in, tokens_out=hit.tokens_out,
                cost_usd=hit.cost_usd, cached=True,
            )
            return Rewrite(hit.text, record)
        try:
            message = get_rewrite_llm().invoke([
                SystemMessage(REWRITE_SYSTEM_PROMPT),
                HumanMessage(f"Sources searched: {', '.join(sources or ['all'])}\nQuery: {query}"),
            ])
            tokens_in, tokens_out, cost = _usage(message)
            text = _one_line(message.content)
            error = None if text else "empty answer"
        except Exception as exc:  # a failed rewrite must not stop a check
            tokens_in = tokens_out = 0
            cost, text = None, ""
            error = f"{type(exc).__name__}: {exc}"[:MAX_ERROR_CHARS]
        record = RewriteRecord(
            model=model, tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=cost, error=error
        )
        if error:
            return Rewrite(query, record)  # not cached: the next try may work
        if self.cache is not None:
            self.cache.entries[key] = CachedRewrite(
                text=text, tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=cost
            )
        return Rewrite(text, record)
