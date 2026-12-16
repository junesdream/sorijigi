# Retrieval experiment: pilot (10 questions per variant)

First paid and local run of the harness (`retrieval_harness.md`), as the plan asks (section 5,
stage 3: "pilot of 10 questions first for latency"). Dev sets only; no held-out set exists or is
frozen. **The metrics below are not evidence for or against a variant**: ten questions, one
set. The pilot's job was to find bugs, measure latency and cost, and correct the estimates of
`retrieval_experiment_plan.md` section 9.

Run on 2026-12-16, branch `feat/retrieval-experiment`, 8-core / 8 GB Apple-silicon laptop, home
network; whether other programs were running was not checked. Raw files: `backend/evals/results/pilot/<variant>/` (rows, traces,
`manifest.json`), `pilot/e2e/` (one end-to-end case with its search log), `pilot/ragas/`.

The reranker timing was redone afterwards on Apple MPS, a second reranker was added, and
ambiguous labels are now left out of scoring: see [Follow-up](#follow-up-2026-12-16-later) at
the end. The first-run numbers below stay as measured (CPU, fp32).

## Setup

- **Questions:** the first 10 of set `v2` (the hard set), both source modes: 20 searches per
  variant. `p1` and `agent` were not piloted.
- **Order:** `base`, `rerank`, `rewrite`, `chunk-overlap`, `chunk-heading`, `chunk-semantic`,
  then the RAGAS pilot. Sequential, one at a time.
- **RAGAS pilot input:** one end-to-end case (`partly_ai_bassline`, 4 checks, baseline
  retrieval, `gpt-5-mini` agent) with its search log, judged by `claude-haiku-5-5` on the
  Anthropic API. That is 4 samples, not 10: a case has at most 4 checks, and `run_cases.py`
  takes one `--case`.
- **Budget:** hard stop at $1 of OpenRouter spend. Checked against the account's usage counter
  (`GET /api/v1/key`) after every run.

## Spend

| Item | OpenRouter | Anthropic judge |
|---|---|---|
| Query embeddings (6 x 20 searches) and the variant index builds (built twice) | about $0.003 together (counter minus manifests; not separable) | |
| `rewrite`: 20 `gpt-5-mini` calls | $0.0274 | |
| End-to-end case, 4 checks | $0.0234 | |
| RAGAS pilot (3 attempts, 2 of them failed on bugs, see below) | $0 | 107,076 tokens in, 49,445 out |
| **Total** | **$0.0537** (account counter: 18.777897 to 18.831646) | about $0.035 |

- OpenRouter: 5 % of the $1 stop. The manifests add up to $0.0508; the counter shows $0.0029 more
  (embeddings, builds), so the two agree.
- Judge: Anthropic reports tokens, not a cost. The figure is computed from the list price of
  `claude-haiku-5-5` ($0.10 / $0.50 per million input / output tokens, prompts up to 100K
  tokens; the price table cached in the `claude-api` skill on 2026-11-03), not reported. The
  manifest of the successful run has `cost_usd: null` because no `--price-in/--price-out` was
  given. The two failed attempts are not in any manifest (the first made no billed call, the
  second's 27,616 / 14,736 tokens were billed and discarded).

## Per variant (v2, first 10 questions)

Filtered = the node's own source filter (as in the live app); unfiltered = no filter.
f = file, f+s = file and section. Latency is per search, p50 / p95.

| Variant | f hit@3 filt. | f+s hit@1 / @3 filt. | MRR@20 filt. | node recall | f hit@3 unfilt. | context chars |
|---|---|---|---|---|---|---|
| `base` | 9/10 | 2 / 6 | 0.436 | 7/10 | 5/10 | 3,566 |
| `rerank` | 10/10 | 5 / 8 | 0.649 | 8/10 | 9/10 | 5,118 |
| `rewrite` | 10/10 | 5 / 8 | 0.657 | 8/10 | 8/10 | 4,143 |
| `chunk-overlap` | 8/10 | 4 / 6 | 0.522 | 6/10 | 5/10 | 1,943 |
| `chunk-heading` | 8/10 | 3 / 6 | 0.508 | 7/10 | 5/10 | 2,832 |
| `chunk-semantic` | 9/10 | 2 / 4 | 0.314 | 4/10 | 7/10 | 6,417 |

| Variant | Search ms | Extra stage | Wall (20 searches) | OpenRouter | Errors |
|---|---|---|---|---|---|
| `base` | 414 / 520 | none | 8 s | about $0 | 0 |
| `rerank` (CPU, fp32) | 587 / 819 | rerank p50 43.0 s, p95 59.2 s (327 pairs, 2.3 s per pair) | 974 s (first run: 224 s cold start) | $0 | 0 |
| `rewrite` | 454 / 509 | rewrite p50 6.2 s, p95 7.8 s (20 calls, 0 failures) | 133 s | $0.0274 | 0 |
| `chunk-overlap` | 396 / 449 | none; 200 chunks, build 5 s | 8 s | about $0 | 0 |
| `chunk-heading` | 418 / 548 | none; 126 chunks, build 4 s | 8 s | about $0 | 0 |
| `chunk-semantic` | 358 / 405 | none; 52 chunks, build 13 s | 7 s | about $0 | 0 |

Build times are whole-process wall times of `ingest --chunking <name> --force`, import included.

What can be said without over-reading ten questions:

- `rerank` and `rewrite` each fixed misses that `base` has on the same questions; the three
  chunking variants did not beat `base` on file hit@3 (8/10 vs 9/10 for overlap and heading).
  The gate would judge a 10-point file-hit loss on a set of 60, not on 10.
- `chunk-semantic` built 52 chunks for 93 sections: much larger chunks (6.4k characters of
  context per search against 3.6k), and the lowest section hit. That is a different trade from
  the other two, not a smaller version of them.
- `chunk-overlap` gives the model about half the context of `base` (1.9k characters), so an
  end-to-end run changes in the model's input as well as in retrieval.
- A single end-to-end case is not a result: 3 of 4 verdicts matched, `$0.0234`, 83.8 s.

## RAGAS pilot (Anthropic judge, 4 samples)

| Context precision | Context recall | Faithfulness |
|---|---|---|
| 0.836 | 0.917 | 0.522 |

Four findings of one case: shown to prove the path works, not to be compared. Cost of the
judge: 34 calls started, 79,424 tokens in, 34,701 out, 45 s wall: per sample 8.5 calls, about
19.9k in / 8.7k out, 11 s, about $0.0063 at the list price. The usage recorder does see the
Anthropic calls made inside RAGAS (tokens are not `null`).

## Bugs found and fixed (each with a test)

| # | Where | What happened | Fix | Test |
|---|---|---|---|---|
| 1 | RAGAS judge | `claude-haiku-5-5` rejects `temperature` (HTTP 400, all 12 calls). My client set `temperature=0`, and RAGAS sets its own 0.01 on the model before every call | no temperature on the client (`llm.py`); RAGAS adapter built with `bypass_temperature=True`; `JudgeInfo.temperature` is `None` | `test_the_judge_client_is_anthropic_and_needs_a_real_key` (payload has no temperature), `test_ragas_does_not_set_a_temperature_on_the_judge` |
| 2 | RAGAS judge | every complete answer counted as "not finished": `langchain-anthropic` 1.9 sets `finish_reason: end_turn`, which RAGAS reads first and accepts only as OpenAI / Vertex values. 12 calls billed (27.6k / 14.7k tokens), no score | own finish check on Anthropic's `stop_reason` (`end_turn`, `stop_sequence`; `max_tokens` is a real cut) | `test_a_complete_anthropic_answer_counts_as_finished`, `test_an_answer_cut_by_the_token_limit_does_not_count_as_finished`, `test_ragas_judges_with_the_anthropic_finish_check` |
| 3 | `ragas_eval.py` | with every judge call failed it still wrote a manifest ("120 calls", all scores `None`) and exited 0 | `JudgeInfo.scores_missing`, a warning, exit code 1 when no score exists; "calls" documented as calls started, retries included | `test_failed_judge_calls_show_as_missing_scores` |
| 4 | `retrieval_eval.py` | `build_index()` returned the build time but the manifest kept `build_seconds: null` | passed through `build_seconds_of(result)` (None when the index was up to date) | `test_a_build_has_a_time_only_when_the_index_was_rebuilt` |

My earlier check of the RAGAS wrapper (read the source for Anthropic's `stop_reason`) was
incomplete: it missed the `finish_reason` branch that runs first. Bugs 1 and 2 only show against
the real API, which is what the pilot was for. Tests were written, not run (the developer runs
them).

## Found, not changed

- **The reranker is too slow on this CPU.** Measured: about 2.3 s per pair, 37 s per search;
  the plan assumed 0.1-2 s. Decided afterwards: run it on Apple MPS in float16 and, if that is
  still above 5 s at p50, add a smaller reranker. Both done, see the follow-up.
- **Rewrites are not shared between the two modes.** The prompt includes the source ids, so the
  cache key differs and the second mode makes its own calls (20 calls for 20 searches). The plan
  expected the second mode to be free. Decided afterwards: no shared cache, so the estimates
  below stay as measured.
- **Rewrite cost is hidden reasoning:** 142 tokens in, 666 out per call on average, for a
  one-sentence output; $0.00137 per call, 6.2 s. A lower reasoning effort would cut both; not
  tried (it would change the variant).
- RAGAS legacy metric classes print `DeprecationWarning`s (pinned `<1.0`, known).
- The cold start of 224 s in the `rerank` manifest is mostly the first weight download (the weight tensors
  loaded in about a second).
- Not piloted: `p1` and `agent` sets, `--control`, `unfiltered` agent replay, the semantic
  chunker with other settings, anything on the held-out sets.

## Full-run estimates, replaced by measured values

Retrieval stage: 130 questions x 2 modes = 260 searches. End-to-end stage: dev 3 runs + H-e2e
3 runs, about 222 checks, 2.3 searches per check (plan). OpenRouter cost only, unless noted.

| Variant | Retrieval stage (was) | End-to-end stage (was) | Basis |
|---|---|---|---|
| `base` | about 2 min (4 min), under $0.01 | about 31 min, about $1.36 (unchanged) | 0.4 s per search; the e2e case cost $0.0059 per check, as in R2 |
| `rerank` | CPU: about 2.7 h; **MPS fp16: about 52 min** (5-15 min), $0 | CPU: about 5.8 h; **MPS fp16: about 2.1 h** (31 min + 0.2-5 s per check), about $1.36 | CPU 37.5 s, MPS 12.1 s per search (0.8 s search + 11.3 s rerank); checks share one device, so no overlap gain |
| `rerank-jina` (new) | about 24 min, $0 | about 1.2 h, about $1.36 | 5.5 s per search (0.5 s + 5.0 s rerank), MPS fp16 |
| `rewrite` | about 29 min (8-20 min), about $0.36 (about $0.1) | about 50 min (36-45 min), about $2.1 ($1.7-2.0) | 260 calls and about 510 calls at $0.00137 and 6.2 s |
| `chunk-overlap` | about 2 min + 5 s build | about 31 min, $1.0-1.7 (unchanged, not measured) | half the context of `base` |
| `chunk-heading` | about 2 min + 4 s build | about 31 min, $1.0-1.7 (unchanged, not measured) | |
| `chunk-semantic` | about 2 min + 13 s build | about 31 min, upper end of $1.0-1.7 or above | 1.8 x the context chars of `base` |
| RAGAS, 30 samples per variant | | about 6 min, about $0.19 on the judge (was $0.4-1.5) | 11 s and $0.0063 per sample; n = 4 |

Totals (plan: core $4-6 likely, $7.5-11 worst case; caps $12 core, $25 with optional measures):

- Stages 3-4 for the five variants plus the baseline: about 1.5 h of machine time with the MPS
  reranker (3.3 h on the CPU; plan: 1-1.5 h), plus 24 min if Jina is run too, and about $0.4 on OpenRouter (plan: $0.1-0.2).
- Stage 5 if all five pass the gate: about $6.5-8.6 and about 4.3 h with the MPS reranker
  (8 h on the CPU; plan: $6-9.5, 2.5-3.7 h); the rerank end-to-end run is 2.1 h of it, and a
  Jina end-to-end run would add about 1.2 h and $1.36. Money stays inside the plan's cap.
- Optional RAGAS for six variants: about $1.1 on the judge and 35 min.
- Every figure rests on 10 questions, 4 judged findings and one end-to-end case; the rerank
  timing was taken without checking that the machine was idle. The stage rule of the plan still holds: a
  stage that reaches 1.5 times its estimate stops and reports.

## Before the full run

1. Write and freeze H-ret / H-agent / H-e2e (the human cost in the plan, unchanged). The four
   ambiguous H-e2e labels are handled by `--exclusions`, see below.
2. Decide which reranker goes into the gate: bge (better on the pilot, 10.8 s p50) or Jina
   (3.7 s p50, weaker on the pilot, non-commercial license, runs its own code). Both fail the
   +1 s p95 line for the live app, so neither can be `live_app_ok` on this hardware.
3. Run the new tests (`pytest`, `ruff`): nothing written in this step has been run through them.

## Follow-up (2026-12-16, later)

Three decisions from the pilot report, done.

### 1. Reranker on Apple MPS, and a second reranker

`LocalCrossEncoder` (`llm.py`) now runs on MPS in float16 when the device works, else on the CPU
in float32; pairs go through in batches of 16 sorted by length (restored to the original order);
if MPS fails during scoring it moves to the CPU once and records why. The manifest records
`device`, `dtype`, `device_fallback`, `max_length`, `batch_size`, `trust_remote_code`.

**torch 2.15 cannot be used for this on macOS 14.** On this machine (macOS 14.7) `torch` 2.15.0
aborts the whole process on the first linear layer on MPS (an Objective-C exception,
`arrayViewWithShape:strides:`, not catchable from Python), in float32 and float16 alike. 2.8, 2.10,
2.12, 2.13 and 2.14 run. So: (a) the `rerank` extra is pinned `torch>=2.5,<2.15` (the lock moved
only torch, 2.15.0 to 2.14.1; the environment was synced with `--inexact` so no other extra was
removed), and (b) the device is tried in a child process first (`mps_usable()`), because a fault
like this cannot be caught: if the probe dies, the CPU is used. On a machine with macOS 15 the pin
may not be needed; it is cheap to keep.

| Run (10 questions of v2, 20 searches) | Device | rerank p50 / p95 | mean per search | Wall | Cold start |
|---|---|---|---|---|---|
| bge, first pilot (torch 2.15) | CPU fp32 | 43.0 s / 59.2 s | 37 s | 974 s | 224 s (download) |
| **bge, re-timed** | **MPS fp16** | **10.8 s / 19.7 s** | 11.3 s (0.69 s per pair) | 243 s | 18 s |
| **jina-reranker-v2-base-multilingual** | **MPS fp16** | **3.65 s / 9.2 s** | 5.0 s (0.31 s per pair) | 113 s | 14 s |

- bge p50 is 10.8 s, above the 5 s line, so Jina was added and timed, as decided. Jina's p50 of
  3.65 s is under it; its p95 of 9.2 s is not under the +1 s p95 line of the gate. Neither
  reranker is usable in the live app on this machine; both are fine for an experiment.
- **Same result, faster:** MPS fp16 returned the same top-4 chunk list as the CPU fp32 run in all
  20 searches, so every hit metric and the MRR are identical to the first pilot. On 19 pairs the
  scores differ by at most 0.0009 (bge) and 0.0003 (Jina) and the top 5 are the same.
- **Jina on the pilot questions** (filtered): file hit@3 9/10, file+section hit@3 7/10, MRR 0.51,
  node recall 9/10; unfiltered: 8/10, 3/10, 0.28. bge: 10/10, 8/10, 0.65, 8/10; unfiltered 9/10,
  6/10, 0.52. Its top 3 equals bge's in only 2 of 20 searches. Ten questions: no conclusion.
- Jina's costs, to decide knowingly: license **CC-BY-NC-4.0** (non-commercial use only), and the
  repository ships its own modelling code, so `trust_remote_code=True` runs that code (pinned
  commit `9cfeff2d`, scanned: no network, shell, `exec` or pickle use; it needs `einops`, added
  to the `rerank` extra). Its code imports a helper that transformers 5 removed
  (`create_position_ids_from_input_ids`); a four-line copy of the transformers 4 function is
  put back for that model only (`llm.py`, tested).
- `RERANK_MODEL` (default `BAAI/bge-reranker-v2-m3`, so the defaults are unchanged) and
  `--rerank-model` choose between the two pinned entries of `rag/constants.py::RERANKERS`; the
  variant id is `rerank` or `rerank-jina`. Raw files: `pilot/rerank-mps/`, `pilot/rerank-jina/`.
- Tests: `test_reranker_device.py` (device choice, the crash-isolated probe with a dead child,
  length-sorted batches in the original order, the MPS to CPU fallback, a CPU error not
  swallowed, pinned commits, remote code only for Jina, variant ids, the position ids) and
  `test_manifest.py` (device fields).

### 2. Rewrite: no shared cache

Kept as it is: the rewrite of a search is cached per (source ids, query), the two source modes
make their own calls. The cost and time estimates in the table stay as measured.

### 3. Ambiguous labels are not scored

`evals/exclusions.py` reads the label sidecar (`heldout_labels.json`) and returns every
(case, check, verdict | monetization) whose label has `"scoring": "excluded"`: today four, three
monetization and one verdict (the Deezer check of `h_udio_partly_ytm_apple_deezer` is excluded on
both counts). `run_cases.py --exclusions <sidecar>` passes them to `reporting.py`, which

- leaves each excluded label out of its own rows only (the other label of the same check is still
  scored), in the table, the accuracy lines, the multi-run percentages and the result file;
- lists the answers to excluded labels apart: a block under the summary and `excluded` in the
  result JSON (case, run, check, kind, proposed label, answer);
- keeps every finding in the result file, so the judge and `ragas_eval.py` still see them.

`safety_metrics.py --exclusions <sidecar>` applies the same set, so its figures and the run
summary cannot disagree, and prints the excluded labels. Without the flag nothing is skipped (the
dev cases have no ambiguous labels); the published baseline numbers are reproduced unchanged.
The held-out run needs `--exclusions` (the case files themselves carry no mark). The parsing
helpers (`SearchCall`, `query_of`, `parse_chunks`) moved from `reporting.py` to
`search_calls.py` to keep `reporting.py` under 300 lines. Tests: `test_exclusions.py` (13).
