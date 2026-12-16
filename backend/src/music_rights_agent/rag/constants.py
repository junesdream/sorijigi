"""Constants of the retrieval experiment (docs/evaluation/retrieval_experiment_plan.md).

No imports: usable without the optional extras (rerank, chunk-semantic)."""

# Reranker. Pinned commit of the Hugging Face repository (looked up on 16 Dec 2026, Apache-2.0,
# `model.safetensors` present). Only safetensors are loaded, never a pickle, and never an
# unpinned or other repository (the same rule as the CLAP model in audio/constants.py).
RERANK_MODEL_ID = "BAAI/bge-reranker-v2-m3"
RERANK_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
# The longest policy chunk is about 820 tokens, so nothing is cut at this length; the number of
# pairs that are longer anyway is counted and logged.
RERANK_MAX_LENGTH = 1024
RERANK_BATCH_SIZE = 8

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
