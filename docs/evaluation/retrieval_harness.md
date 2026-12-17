# Retrieval experiment harness

What was built for `retrieval_experiment_plan.md` (section 8) and how to use it. Nothing here
changes the live app: with the defaults the search issues the same store calls as before
(checked against the old `search_policy` on random fake stores), the live collection `policies`
and its index hash are unchanged. A 10-question pilot of every variant (`retrieval_pilot.md`) and
the full retrieval stage on the dev sets and the frozen H-ret have run (`retrieval_experiment_results.md`:
no variant passed the gate). `rerank` was then run end to end as an exploratory run outside the gate
(section 11 there). `evals/experiment_tables.py` prints the retrieval tables, `evals/e2e_compare.py`
compares two end-to-end runs.

## Switches

| Setting (`.env`) | Flag (evals) | Values | Effect |
|---|---|---|---|
| `RERANK` | `--rerank` | `off` (default), `cross` | top 20 per source, ordered by a local cross-encoder (pinned revision, safetensors, loaded at the first search), then the node's usual k per source. It runs on Apple MPS in float16 when that works (tried in a child process first), else on the CPU in float32; the manifest records device, dtype and any fallback. The reranker scores the question as asked, not the rewrite. |
| `RERANK_MODEL` | `--rerank-model` | `BAAI/bge-reranker-v2-m3` (default), `jinaai/jina-reranker-v2-base-multilingual` | which pinned reranker `RERANK` uses (`rag/constants.py::RERANKERS`); variant id `rerank` or `rerank-jina`. Jina is CC-BY-NC-4.0 (non-commercial) and runs its own modelling code (`trust_remote_code`, pinned commit). |
| `REWRITE` | `--rewrite` | `off` (default), `llm` | one call to `REWRITE_MODEL` (default `openai/gpt-5-mini`) per search; the prompt gets only the query and the source ids, a failed call falls back to the query and is recorded. |
| `CHUNKING` | `--chunking` | `section` (default), `overlap`, `heading`, `semantic` | selects the collection: `policies` or `policies__<name>`, built from the raw markdown (`rag/chunking.py`). Chunk labels stay valid: `file`, parent `section`, `sections_touched`, `boundary`. |

Extras (not in the core install or CI): `uv sync --extra rerank` (torch is held below 2.15: 2.15.0
aborts the process on MPS under macOS 14; use `uv sync --inexact` to keep other extras installed),
`--extra chunk-semantic`
(`langchain-experimental`, which its maintainers have marked as sunset), `--extra ragas`
(`ragas>=0.4,<1.0`: the metric classes used are deprecated in favour of
`ragas.metrics.collections` and removed in 1.0).

Build a variant index: `cd backend && uv run python -m music_rights_agent.rag.ingest --chunking
heading` (the hash includes the chunker settings; `section` keeps today's hash).

## Commands

```bash
cd backend
# retrieval stage (embeddings only, plus rewrite calls with --rewrite llm)
uv run python evals/retrieval_eval.py --dry-run                  # counts the work, calls nothing
uv run python evals/retrieval_eval.py                            # baseline, same CSV as before
uv run python evals/retrieval_eval.py --rerank cross --output-dir evals/results/runs/rerank
uv run python evals/retrieval_eval.py --rewrite llm --rewrite-cache evals/results/rewrites.json
uv run python evals/retrieval_eval.py --control                  # depth 20 cut to k == plain search
uv run python evals/compare_retrieval.py <base dir> <variant dir> --write   # gate + decision

# end-to-end stage (paid: the agent model)
uv run python evals/run_cases.py --output r.json --search-log r_searches.json [--rerank cross]
uv run python evals/safety_metrics.py r.json                     # false-permissive, evidence file
#   held-out run: add --exclusions evals/<label sidecar>.json to both run_cases.py and
#   safety_metrics.py: labels the sidecar marks ambiguous are not scored and are listed apart
uv run python evals/e2e_compare.py base.json r.json [--completed-only] [--drop-case ID]
uv run python evals/ragas_eval.py r.json r_searches.json --dry-run   # then without --dry-run
#   ragas_eval.py also takes --exclusions (an excluded verdict label leaves no sample)
#   add --price-in/--price-out (USD per million tokens) to get a dollar figure, see below

# held-out sets (to be written): freeze once, before the first variant run
uv run python evals/freeze.py write      # records SHA-256 in evals/heldout_freeze.json; commit it
uv run python evals/freeze.py check
```

Every retrieval run writes `evals/results/runs/<run id>/` (or `--output-dir`): the rows
(`retrieval_rows.csv`: legacy columns plus MRR over the ranked top 20, distinct-section hit@3,
node recall, context size, pool > 4 stratum, per-stage ms), every search trace (`traces.json`)
and `manifest.json`. The plain baseline run over the development sets also rewrites the tracked
`retrieval_eval.csv` with its old columns. An end-to-end run with `--output` writes
`<output>.manifest/manifest.json` next to the result file.

## RAGAS judge

`evals/ragas_eval.py` judges with **Claude Haiku (`claude-haiku-5-5`) on the Anthropic API
directly** (`langchain-anthropic`, `ANTHROPIC_API_KEY` in `backend/.env`; `.env.example` has the
placeholder `sk-ant-your-key-here`, which counts as "no key"). The model is the setting
`RAGAS_JUDGE_MODEL`, not a flag, so every variant is judged by the same model; each `ragas` run
records it (`judge.model`, `judge.provider`, ragas version, metrics, sample count) in its
`manifest.json`, and a comparison of two variants should check that the two `judge.model` values
are equal.

Cost is counted apart from OpenRouter: the manifest's `cost.total_usd` is 0.0 for a RAGAS run
(no OpenRouter call), and `judge` holds the calls and tokens the usage recorder saw. Anthropic
reports tokens, not a cost, and the project never estimates one, so `judge.cost_usd` is empty
unless you pass `--price-in` and `--price-out` (USD per million tokens, from Anthropic's price
list); it is then marked as computed from those prices. The model rejects a `temperature`
(HTTP 400), so none is set and RAGAS's own is bypassed; RAGAS's finish check is replaced by one on
Anthropic's `stop_reason`. `calls` counts calls started (retries included); a run where no score
came back records `scores_missing` and exits with code 1. If the recorder sees no call (RAGAS runs
the judge in its own tasks), calls and tokens stay `null` ("not measured"), not zero.

## Where the harness differs from the plan

- **Latency stages:** the query embedding and the vector search are one Chroma call, so they are
  reported together as `search_ms`; rewrite and rerank have their own stage.
- **Baseline search time:** `retrieval_eval.py` always asks 20 candidates per source to get the
  ranked list, so `search_ms` of `base` is for k = 20, not 4. The difference is small next to
  the embedding call, but latency for the live app should be read from the pilot with the
  settings of the live app (`search_policy`), not from these rows.
- **Flags:** `--rerank/--rewrite/--chunking` (the names of the settings) instead of one
  `--variant`.
- **Gate and latency:** the plan says a variant above +1 s p95 is "still measured but marked not
  for the live app". The gate implements that reading: latency sets `live_app_ok` and does not
  block the end-to-end stage. Change `experiment_gate.py` if the other reading is wanted.
- **RAGAS judge and cost:** Anthropic directly (not the OpenRouter `JUDGE_MODEL`), see above;
  the plan's "existing judge model" and its cost per sample do not apply.

## What is not covered yet

- H-ret (51 questions) and H-e2e (7 cases) are written and frozen; H-agent is not written
  (it needs the queries of a baseline end-to-end run on H-e2e, labelled by hand). No end-to-end or
  RAGAS run of any variant has been made.
- The pilot ran the reranker, the semantic chunker and the RAGAS calls once (10 questions per
  variant, 4 RAGAS samples). On this CPU the reranker takes about 37 s per search, too slow
  for live use; see `retrieval_pilot.md` for that and the corrected estimates.
- The tests in `backend/tests/` (chunking, pipeline, index naming and hash, metrics, safety
  metrics, gate, freeze, manifest, search log, RAGAS samples) were written, not run, in this
  step; the developer runs them.

## CI gate (offline)

The `eval-gate` job of `.github/workflows/ci.yml` needs no API key and makes no model call. It runs
`evals/freeze.py check` (the frozen held-out sets are unchanged), `evals/safety_metrics.py
--max-severe 0` on the stored end-to-end results `regression_20261208.json` (dev labels) and
`exp/e2e/base_held.json` (held-out labels and exclusions), and the retrieval metric, gate, freeze,
exclusion and safety tests. It fails if a held-out file or a label is edited after the freeze, or
if a label or code change turns a stored finding into a severe false-permissive one (label
`not_allowed`, answer `allowed`). It does not re-run a model: a new run's numbers are not checked
by CI. Locally: the same commands from `backend/`.
