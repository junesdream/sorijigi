# Model ablation (P8.3)

Question: does a cheaper non-OpenAI model give the same answers as `openai/gpt-5-mini` in the
unchanged agent? Measured only; neither the prompt, the limits nor the labels were changed for
the other models. Raw rows (per run, per check) are in `backend/evals/results/ablation_gemini.json`
and `backend/evals/results/ablation_deepseek.json`.

## Setup

- **Candidates:** chosen from OpenRouter `/api/v1/models`: not Anthropic, not OpenAI, parameters
  `tools` and `structured_outputs`, price at most 3x gpt-5-mini ($0.25 / $2.00 per million tokens
  in / out). Two of four shortlisted models were run:

| Model | In $/M | Out $/M | Context | Reasoning |
|---|---|---|---|---|
| openai/gpt-5-mini (reference) | 0.250 | 2.000 | 400k | yes |
| google/gemini-3.5-flash-lite | 0.300 | 2.500 | 1.05M | yes |
| deepseek/deepseek-v4.1-flash | 0.051 | 0.567 | 1.05M | yes |

- **Not run:** `mistralai/mistral-large-2512` and `qwen/qwen3.7-plus` (shortlisted, no budget
  spent on them).
- **Probe run first:** one case (`no_monetize_youtube_only`), both models: valid `Finding` objects
  through `ToolStrategy`, 4 of 4 (Gemini) and 5 of 5 (DeepSeek) quotes found verbatim in the
  policy files, no errors, $0.0144 together. So both work in the agent loop technically.
- **Ablation run:** `run_cases.py --runs 3 --model <id> --output evals/results/ablation_*.json`,
  15 cases, 40 checks per run, 120 checks per model, draft and confirmed labels (same as
  Iteration 9), concurrency 3. Same code, prompt, limits (6 searches, 8 model calls, 90 s per
  check) and labels as Iteration 9.
- **Reference:** Iteration 9 (gpt-5-mini), `docs/evaluation/iterations.md`.

## Results

| Metric | gpt-5-mini (Iteration 9) | gemini-3.5-flash-lite | deepseek-v4.1-flash |
|---|---|---|---|
| Verdict accuracy, mean (min-max of 3 runs) | **94 %** (92-95) | 68 % (62.5-72.5) | 71 % (67.5-75) |
| Monetization accuracy, mean (min-max) | **84 %** (82-88) | 67 % (65-67.5) | 74 % (72.5-77.5) |
| Unstable checks (verdict + monetization) | 14 (4 + 10) | 35 (20 + 15) | 32 (17 + 15) |
| Checks stopped by a limit (of 120) | not recorded | 1 (search limit) | 16 (14 search limit, 2 timeout) |
| `unclear` chosen by the model, not by a stop | not recorded | 10 verdicts, 10 monetization | 0 |
| Total cost | $0.8774 | $0.4541 | $0.2669 (lower bound) |
| Total time | 1503 s | 246 s | 590 s |
| `youtube_channel` monetization correct (of 15) | 2 | 0 | 0 |

"Unstable" = a check whose answer was not the same in all 3 runs, counted per metric (as in
Iteration 9). DeepSeek's cost is a lower bound: 2 nodes reported no cost. Cost and time are for
all three runs together; time is wall-clock with 3 cases in parallel and depends on the provider
route and load that day.

## What the numbers say

1. **Neither model comes close to gpt-5-mini on this setup.** The gap is 23-26 points on the
   verdict and 10-17 on monetization. The runs of one model differ by up to 10 points (Gemini
   verdict 62.5 to 72.5), so the gap is larger than the noise, but not by an order of magnitude on
   monetization. A single check is 2.5 points of one run.
2. **The two models fail in different ways.** DeepSeek often does not finish: 16 of its 120
   checks (13 %) ended as `unclear` because the agent hit the search limit of 6 (14 times) or the
   90 s timeout (2 times). Each stopped check counts as a miss in both metrics. Of the checks that
   did finish, 85 of 104 verdicts (82 %) and 89 of 104 monetization values (86 %) matched. That
   second figure is close to gpt-5-mini's 84 %, but it is not a fair comparison: the stopped
   checks may be the harder ones, and gpt-5-mini searches 2.3 times per check on average (the
   Iteration 9 figure for 114 of its 120 checks). Gemini rarely stops (1 of 120) but answers
   `unclear` itself in 10 verdicts and 10 monetization values where the labels name a value.
3. **Cost is not the argument for the switch.** DeepSeek is 0.30x and Gemini 0.52x of the cost
   of gpt-5-mini per 3 runs, but the total of $0.88 for 120 checks is small, and a wrong or
   `unclear` verdict is the product failing, not a cost saving. Gemini is the fastest (0.16x
   of the time).
4. **`youtube_channel` monetization does not separate the models.** All three are at 2 of 15 or
   below (gpt-5-mini 2, both others 0; the answers are `allowed` 10 and 11 times, `unclear` 5
   and 4 times). That is the open label question from Iterations 8 and 9 (is the YPP sentence a
   condition?), not a model property.

## Limit of this comparison

The prompt, the output rules, the limits and the labels were tuned on gpt-5-mini over Iterations
4 to 9: the wording of the monetization rules, "search at least twice, once about earning money",
the cap of 6 searches and the timeout of 90 s all follow what gpt-5-mini did. The other models
got none of that tuning. The ablation therefore measures how well each model fits this
configuration, not how good the model is: DeepSeek would probably gain from a higher search or
time limit (most of its misses are stops), Gemini from a prompt that discourages `unclear`. Not
tried, because each such change is a new tuning loop on 40 labels, and a model that needs one is
not a drop-in replacement.

Also: 15 cases and 3 runs per model (one flipping run is enough to make a check unstable), draft
labels included, one provider route per model, prices from the model list and not from the
provider endpoints (the cost column is what OpenRouter reported per call). The Iteration 9 run
used the same labels but was run earlier, so provider load and routing may differ.

One bug surfaced while preparing these runs: a log warning "Blocked deserialization of
`music_rights_agent.schemas.track.Distributor`" in every run since the `distributor` field was
added (Iteration 9 included). It had no effect on the numbers above (the raw value was
re-validated to the same enum), and is fixed; see `docs/decisions.md`, Step 39.

## Larger models (14 Dec 2026)

Question: does a larger model beat `openai/gpt-5-mini` on the same 18 cases (50 checks per run)?
Raw rows (per check, with the full findings) are in `backend/evals/results/ablation_claude_opus_5_5.json`
and `backend/evals/results/ablation_claude_sonnet_5_5.json`; the reference is the regression run R2,
`backend/evals/results/regression_20261208.json` ([R2 in iterations.md](iterations.md#regression-check-with-edge-cases-and-abstention-r2)).
Same code, prompt, limits, retrieval mode (`agent`), labels (draft and confirmed) and cases as R2.

### Setup

- **Claude models:** `claude-opus-5-5` and `claude-sonnet-5-5`, called directly through the
  Anthropic API (`--provider anthropic`, `backend/evals/run_cases.py`), not through OpenRouter.
  Two settings differ from the gpt-5-mini runs, and the models needed both (Step 76):
  the answer comes back through `ProviderStrategy` (native structured output) instead of
  `ToolStrategy`, and no `temperature` is sent (`llm.py` sets `temperature=0` for OpenRouter only).
- **One run each**, not three.
- **Blocked:** `openai/gpt-6.3-astra`, `openai/gpt-6.2-astra`, `openai/gpt-6-astra` and `openai/gpt-5`
  were tried and answered 404 "guardrail restrictions and data policy" with the school's
  OpenRouter key (as reported by the developer; no data policy was changed). Only `gpt-6.3-astra`
  left a file, `backend/evals/results/ablation_gpt_6_3_astra.json`: 47 of 50 checks ended with
  `OpenAIModelNotFoundError` after 2.0 s in total and 0 tokens; the other 3 are license checks
  that answer `unclear` ("No terms for this tool in the knowledge base") without a model call.
  It has no model answers, so its accuracy figures (6.0 % verdict, 14.0 % monetization) are the
  placeholders of stopped checks and are not reported as results.

### Results

| Model | Provider | Runs | Verdict | Monetization | Time | Tokens in / out |
|---|---|---|---|---|---|---|
| openai/gpt-5-mini (R2) | OpenRouter | 3 | 90.7 % (88-94) | 91.3 % (90-92) | 1233.5 s for 3 runs | not in the file |
| claude-opus-5-5 | Anthropic (direct) | 1 | 92.0 % | 86.0 % | 207.3 s | 685,405 / 49,473 |
| claude-sonnet-5-5 | Anthropic (direct) | 1 | 92.0 % | 84.0 % | 161.0 s | 589,793 / 46,150 |

- **Cost: not reported** for the Claude runs. The Anthropic API returns tokens but no cost; both
  files have `total_cost_usd` 0 and 47 nodes without a cost, which means "unknown", not "free".
  No price was assumed and none was estimated from the tokens. gpt-5-mini cost $0.9168 in R2
  (a lower bound: one node reported no cost), so cost cannot be compared.
- Time is wall-clock with 3 cases in parallel. R2 does not store the time per run; its 3 runs
  took 1233.5 s together (about 411 s per run, derived). Provider route and load differ, so
  the times are not a comparison of the models.
- Neither Claude run had a stopped check or an errored case (`errors` is empty in both);
  R2 had one timeout (run 1, `udio_any_platform` / `youtube_channel`).

### Misses per check

Counted from `verdict_rows` and `monetization_rows` of the files (50 rows per run for each).

| Check | Opus verdict | Opus monetization | Sonnet verdict | Sonnet monetization | gpt-5-mini R2, 3 runs: verdict / monetization |
|---|---|---|---|---|---|
| `youtube_channel` | 0 | **5** | 0 | **6** | 4 / **10** |
| `soundcloud` | 3 | 0 | 2 | 0 | 6 / 0 |
| `youtube_music_cid` | 1 | 0 | 1 | 1 | 2 / 2 |
| `spotify` | 0 | 1 | 1 | 1 | 0 / 0 |
| `apple_music` | 0 | 0 | 0 | 0 | 2 / 1 |
| `deezer` | 0 | 1 | 0 | 0 | 0 / 0 |
| Total | 4 | 7 | 4 | 8 | 14 / 13 (of 150 rows) |

The pattern:

1. **`youtube_channel` monetization is the main miss for all three models:** 5 of 7 (Opus), 6 of 8
   (Sonnet) and 10 of 13 (gpt-5-mini, over 3 runs). The label is `conditional` in all 6 cases; the
   models answer `allowed` or `unclear`. Both Claude models miss the same five cases:
   `edge_ai_artwork_only`, `no_monetize_youtube_only`, `partly_ai_bassline`, `suno_pro_remix` and
   `udio_any_platform`. This is the open label question of Iterations 8 and 9 (is the YPP
   sentence a condition?), so a larger model does not remove it.
2. **The Claude models answer `unclear` where gpt-5-mini commits.** Of the 7 Opus monetization
   misses 6 are `unclear` (also for `spotify` of `edge_pro_no_official_download` and `deezer` of
   `edge_udio_remix_mixed`); of the 8 Sonnet misses 4 are `unclear` and 4 are `allowed`. In
   R2 the gpt-5-mini monetization misses are `allowed` or another value, except the one
   placeholder of the stopped check (run 1).
3. **`soundcloud` verdict: `allowed_with_conditions` where the label says `allowed`.** Both
   Claude models and gpt-5-mini do this on `edge_udio_remix_mixed`; it is also the largest
   verdict item of R2 (6 of 14 misses over 3 runs, see Step 71).
4. **`human_ai_mastering_only` / `youtube_music_cid`:** both Claude models and gpt-5-mini
   (R2, run 2) answer `allowed` where the label says `allowed_with_conditions`.

### What the numbers say

The verdict is the same as gpt-5-mini within the noise: 92 % lies inside R2's range of 88-94 %.
Monetization is lower in the two single runs (86 % and 84 % against 90-92 %), but one run
cannot separate that from noise: a check is 2 points, and gpt-5-mini itself moved from 84 %
(Iteration 9) to 90.8 % (R2, same 15 cases, cause not tested; Step 71). So no larger model showed
a gain, and the largest difference is in how often the model answers `unclear`.
**Result: `openai/gpt-5-mini` stays.** The Claude runs also have no cost figure, and the
Anthropic provider exists for evals only; the live app was not changed.

### Limits

- 1 run per Claude model against 3 for the reference; no mean, no range, no unstable-check
  count. A second and third run could move either monetization figure by several points.
- The prompt, rules and limits were tuned on gpt-5-mini (Iterations 4 to 9), so this again
  measures fit to that configuration, not the models in general (see the limit above).
- Not the same harness: `ProviderStrategy` returns an invalid `Finding` as an error, while
  `ToolStrategy` (gpt-5-mini) sends it back to the model for a correction. The Claude runs
  used the API's default temperature, the gpt-5-mini runs `temperature=0`.
- Cost and the gpt-5-mini token use are not available; the time depends on route and load.
- Sonnet is also the default judge model (`JUDGE_MODEL`, `anthropic/claude-sonnet-5.5` through
  OpenRouter, `evals/judge.py`). The judge was not run on these results; if it were, Sonnet would
  grade its own output.
- 18 cases labelled by the developer, draft labels included; the `youtube_channel` labels are
  disputed (see 1 above).
- The four blocked OpenAI models were not measured.
