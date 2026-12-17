"""What one policy search did: the query, the chunks in order, the time per stage.

Written to the retrieved-chunk log of an end-to-end run and read by the eval scripts."""

from pydantic import BaseModel, ConfigDict, Field


class Hit(BaseModel):
    """One returned chunk. `score` is what the search ranked by (the reranker's score when a
    rerank ran, else the vector relevance); `vector_score` is always the vector relevance."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    file: str
    section: str
    source: str
    score: float
    vector_score: float
    chars: int = Field(ge=0)


class StageTimings(BaseModel):
    """Milliseconds per stage. `search_ms` is the query embedding and the vector search together
    (one call of the Chroma store, so they cannot be told apart)."""

    model_config = ConfigDict(extra="forbid")

    rewrite_ms: float = 0.0
    search_ms: float = 0.0
    rerank_ms: float = 0.0


class RewriteRecord(BaseModel):
    """The rewrite call of a search, as the provider reported it (cost never estimated)."""

    model_config = ConfigDict(extra="forbid")

    model: str
    tokens_in: int = Field(ge=0, default=0)
    tokens_out: int = Field(ge=0, default=0)
    cost_usd: float | None = None
    cached: bool = False  # the rewrite came from the eval's rewrite cache, no call was made
    error: str | None = None  # the call failed: the original query was used


class RerankRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str
    revision: str
    pairs: int = Field(ge=0)
    longer_than_max: int = Field(ge=0)  # pairs cut at the model's maximum length


class SearchTrace(BaseModel):
    """One call of the retrieval pipeline. `hits` is what the model gets (the node's final k);
    `ranked` is the whole ranked candidate list, filled only when the caller asks for it."""

    model_config = ConfigDict(extra="forbid")

    query: str
    rewritten_query: str | None = None
    sources: list[str] | None = None  # None = one search over all chunks, no source filter
    chunking: str
    depth: int = Field(ge=0)  # candidates asked per source (or in total without a filter)
    k_final: int = Field(ge=0)
    hits: list[Hit] = Field(default_factory=list)
    ranked: list[Hit] = Field(default_factory=list)
    timings: StageTimings = Field(default_factory=StageTimings)
    rewrite: RewriteRecord | None = None
    rerank: RerankRecord | None = None
