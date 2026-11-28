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
