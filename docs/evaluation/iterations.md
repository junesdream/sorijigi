# Eval iterations

| Date | Change | Checks | Accuracy |
|---|---|---|---|
| 2026-11-26 | P3 baseline (license + youtube_channel) | 20 | 19/20 (95 %) – Udio license wrong |
| 2026-11-26 | Verdicts defined relative to intended use | 20 | 16/20 (80 %) – Udio fixed, 4 Suno regressions |
| 2026-11-26 | Facts fixed as described; condition = ongoing obligation | 20 | 20/20 (100 %) |

Note: 15 cases only, single run each, model openai/gpt-5-mini. Held-out cases and repeated runs follow in P8.

## Iteration 4: first full eval, all checks

All six platforms plus license, 15 cases, 40 checks, one run, model openai/gpt-5-mini.

| Metric | Result |
|---|---|
| Verdict accuracy | 37/40 (92 %) |
| Monetization accuracy | 32/40 (80 %) |
| Total time | 451 s |

Misses (3 verdict, 8 monetization):

| Metric | Case | Check | Expected | Actual | Cause |
|---|---|---|---|---|---|
| verdict | _(fill in)_ | | | | under investigation |
| verdict | _(fill in)_ | | | | under investigation |
| verdict | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |
| monetization | _(fill in)_ | | | | under investigation |

Causes found with `--verbose` (which row each one explains is not recorded above):

1. **Verdict: optional or non-applicable rules treated as conditions.** Optional disclosures
   (e.g. Spotify AI credits) and prohibitions that do not apply to the track (impersonation
   without a real artist's voice) produced `allowed_with_conditions` instead of `allowed`.
2. **Monetization: loose definition of "conditional".** A disclosure duty or a generic
   obligation was read as a monetization condition although the text does not link it to money.
3. **Retrieval: one source crowded out the others** on `youtube_music_cid`
   (`youtube_music`, `youtube_cid`, `distributor`), so relevant chunks never reached the agent.
4. **Label (found during diagnosis):** `human_ai_mastering_only` / `youtube_music_cid` expected
   `allowed` while its own monetization label was `conditional`.

## Iteration 5: planned changes

1. Verdict: a condition counts only if it is mandatory and triggered by this track's facts.
2. Monetization: `conditional` only when the policy text itself links earning to a condition.
3. Retrieval: `search_policy` searches per source (2 chunks per source for multi-source nodes,
   4 for single-source nodes) and merges the hits.
4. Label: `human_ai_mastering_only` / `youtube_music_cid` verdict `allowed_with_conditions`.

| Metric | Iteration 4 | Iteration 5 |
|---|---|---|
| Verdict accuracy | 37/40 (92 %) | 35/40 (88 %) |
| Monetization accuracy | 32/40 (80 %) | 28/40 (70 %) |
| Total time | 451 s | 465 s |

Result: regression. Two systematic causes:

1. **Monetization:** "conditional" was defined by the text "linking earning to a condition",
   which the model read as: no condition once the user already meets it. Conditions that stay
   attached to earning after release were reported as `allowed`.
2. **Verdict:** "mandatory and triggered" was read as "only if the user still has to act".
   A mandatory disclosure or labelling duty that applies to the track, but that the user may
   already have done, was reported as `allowed` instead of `allowed_with_conditions`.

## Iteration 6: planned changes

1. Monetization: the track's facts are fixed. `conditional` = earning is allowed but tied to an
   ongoing duty stated in the text that continues after release, even if the entry condition is
   met; `allowed` only if no such duty is attached.
2. Verdict: a mandatory duty that applies to this track's facts is a condition whether or not
   the user already did it; only optional steps and duties with an absent trigger are not.
3. Eval: `--runs 3` (mean, min/max, per-check agreement) to separate real changes from noise.
   `retrieval_eval.py` keeps hit@3 as "top 3 overall" after the per-source merge.

Results (3 runs, model gpt-5-mini):

| Metric | Result |
|---|---|
| Verdict accuracy | mean 92 % (min 90, max 95) |
| Monetization accuracy | mean 72 % (min 68, max 75) |
| Unstable checks | 14 (5 verdict, 9 monetization); worst: `youtube_channel` and `license` monetization |
| Timeouts | 1 (180 s) |
| Total time | 1360 s |

Finding: the YouTube Partner Program sentence exists in `youtube_altered_content.md` (line 119)
but is often not retrieved, so the `youtube_channel` monetization labels stay `conditional`.
The retrieval fix and the model ablation move to P8.

Learned: single runs are too noisy for prompt decisions (iteration 5 was an over-correction);
compare means over at least 3 runs.
