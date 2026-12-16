"""Constants of the retrieval experiment (docs/evaluation/retrieval_experiment_plan.md).

No third-party imports: usable without the optional extras (rerank, chunk-semantic)."""

from typing import NamedTuple


class Reranker(NamedTuple):
    revision: str  # a commit of the Hugging Face repository, never a branch name
    short: str  # the name in a variant id: `rerank` (the default) or `rerank-<short>`
    trust_remote_code: bool  # the repository's own Python code is run when the model loads


# Rerankers (RERANK_MODEL). Pinned commits, looked up on 16 Dec 2026; only safetensors are
# loaded, never a pickle, and never an unpinned or other repository (the same rule as the CLAP
# model in audio/constants.py).
#  - bge-reranker-v2-m3: Apache-2.0, plain transformers code. The default.
#  - jina-reranker-v2-base-multilingual: CC-BY-NC-4.0 (non-commercial use only) and it ships its
#    own modelling code (`trust_remote_code`): that code, at this commit, runs on the machine.
RERANKERS: dict[str, Reranker] = {
    "BAAI/bge-reranker-v2-m3": Reranker(
        "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e", "bge", False
    ),
    "jinaai/jina-reranker-v2-base-multilingual": Reranker(
        "9cfeff2df7d40d1b78e75e5e9cebec92a99813c9", "jina", True
    ),
}
RERANK_MODEL_ID = "BAAI/bge-reranker-v2-m3"  # the default, and the variant id `rerank`
RERANK_REVISION = RERANKERS[RERANK_MODEL_ID].revision
# The longest policy chunk is about 820 tokens, so nothing is cut at this length; the number of
# pairs that are longer anyway is counted and logged.
RERANK_MAX_LENGTH = 1024
RERANK_BATCH_SIZE = 16  # pairs per forward pass, sorted by length (llm.LocalCrossEncoder)

# First-stage depth when a reranker is on. Every source has at most 19 chunks, so with the source
# filter this is the whole source.
CANDIDATE_DEPTH = 20

# Chunkers (rag/chunking.py). Sizes are characters of the raw markdown.
OVERLAP_CHARS = 600  # about the median section (598)
OVERLAP_STEP_BACK = 120  # characters shared with the previous chunk
HEADING_MAX_CHARS = 1000  # a section above this is split at "###" headings and blank lines
SEMANTIC_PERCENTILE = 95  # breakpoint: a distance above this percentile starts a new chunk
SEMANTIC_MIN_CHUNK_CHARS = 200  # no tiny chunks

# Documents of the retrieval collections. `section` is the baseline: the collection `policies`.
CHUNKINGS = ("section", "overlap", "heading", "semantic")
BASELINE_COLLECTION = "policies"
