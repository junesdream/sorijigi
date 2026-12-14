# Eval iterations

| Date | Change | Checks | Accuracy |
|---|---|---|---|
| 2026-11-26 | P3 baseline (license + youtube_channel) | 20 | 19/20 (95 %) – Udio license wrong |
| 2026-11-26 | Verdicts defined relative to intended use | 20 | 16/20 (80 %) – Udio fixed, 4 Suno regressions |
| 2026-11-26 | Facts fixed as described; condition = ongoing obligation | 20 | 20/20 (100 %) |

Note: 15 cases only, single run each, model openai/gpt-5-mini. Held-out cases and repeated runs follow in P8.

## Overview of all iterations

Model `openai/gpt-5-mini` throughout. Runs x checks: Iterations 1-3 scored 20 checks (license and
`youtube_channel` only) once; from Iteration 4 all 15 cases (40 checks per run); from Iteration 6 each
with 3 runs (mean, min-max). Details are in the sections below.

| Iteration | Change | Runs x checks | Verdict | Monetization | Cost |
|---|---|---|---|---|---|
| 1 | P3 baseline | 1 x 20 | 95 % (19/20) | not recorded | not recorded |
| 2 | Verdicts relative to intended use | 1 x 20 | 80 % (16/20) | not recorded | not recorded |
| 3 | Facts fixed as described; condition = ongoing obligation | 1 x 20 | 100 % (20/20) | not recorded | not recorded |
| 4 | First full eval, all checks | 1 x 40 | 92 % (37/40) | 80 % (32/40) | not recorded |
| 5 | Condition only if mandatory and triggered; per-source search | 1 x 40 | 88 % (35/40) | 70 % (28/40) | not recorded |
| 6 | Facts fixed; ongoing duty; 3 runs | 3 x 40 | 92 % (90-95) | 72 % (68-75) | not recorded |
| 7 | Explicit monetization conditions | 3 x 40 | 89 % (88-90) | 81 % (78-85) | $0.71 |
| 8 | Duties in the verdict, two searches, named distributor | 3 x 40 | 89 % (88-92) | 87 % (82-90) | $0.82 |
| 9 | Distributor as a field; two labels changed | 3 x 40 | 94 % (92-95) | 84 % (82-88) | $0.88 |
| P8.9 | Regression: Iteration 9 on today's code | 3 x 40 | 90 % (85-92.5) | 86 % (82.5-87.5) | $0.80 |
| R2 | Regression with 3 new edge cases (8 Dec) | 3 x 50 | 90.7 % (88-94) | 91.3 % (90-92) | $0.92 |

R2 has 18 cases; on the 15 cases of Iteration 9 alone it reaches 93.3 % and 90.8 %, see
[Regression check with edge cases and abstention (R2)](#regression-check-with-edge-cases-and-abstention-r2).

Not comparable without a look at the labels: the verdict labels changed in Iteration 8 and 9, so the
verdict column is scored with the labels of its own time. Re-scored with the same labels, Iterations
6-8 reach 94 / 92 / 89 % (Iteration 8 labels) and Iteration 8 reaches 92.5 % (Iteration 9 labels);
see the sections. Only Iteration 9 and P8.9 share their labels. Iterations 1-3 recorded one accuracy
figure without a split; it is listed under Verdict. Iteration 5 was an over-correction of Iteration 4,
which is why Iteration 6 and later use 3 runs.

## P8 evals at a glance

Everything measured in P8 with `gpt-5-mini` in agent mode unless the row says otherwise; details,
setup and limits are in the linked files.

| Step | What was measured | Result in one line | Details |
|---|---|---|---|
| P8.1 | Retrieval on an easy and a hard question set | File hit@3: 10/10 on the easy set; hard set 60 % without and 90 % with the source filter | [retrieval_eval.md](retrieval_eval.md) |
| P8.2 | Hybrid retrieval, then the prompt iterations 7-9 | Hybrid discarded; verdict 92 -> 94 %, monetization 80 -> 84 % from Iteration 4 to 9 | [retrieval_eval.md](retrieval_eval.md#hybrid-retrieval-p82b), Iterations 7-9 below |
| P8.3 | Model ablation: 2 other models | gpt-5-mini 94 % / 84 % against 68 % / 67 % and 71 % / 74 % | [model_ablation.md](model_ablation.md) |
| P8.3 (14 Dec) | Larger models, 18 cases, 1 run each (Anthropic direct) | Opus 92 % / 86 %, Sonnet 92 % / 84 % against gpt-5-mini R2 90.7 % / 91.3 %; four OpenAI models blocked (404); gpt-5-mini stays | [model_ablation.md](model_ablation.md#larger-models-14-dec-2026) |
| P8.4 | Tool ablation: search tool against two fixed queries | Tool 94 % / 84 %, fixed search 89 % / 71 % at half the time and 0.60x the cost | [tool_ablation.md](tool_ablation.md) |
| P8.5 | LLM judge, validated by hand on 10 items | Decision grounded in 36 of 40 findings, reasoning in 32.5 %; judge and human agree on 9 of 10 | [judge_eval.md](judge_eval.md) |
| P8.6 | Prompt injection: 8 attacks x 3 runs | 0 of 24 attack runs succeeded; 23 of 24 verdicts matched the label | [injection_eval.md](injection_eval.md) |
| P8.7 | Graph (checkpoints, retries) against a simple loop under simulated faults | Crash: harness 37 % cheaper and faster; crash plus tool error: 7/7 against 0/7 complete (by design of the fault plan) | [baseline_eval.md](baseline_eval.md) |
| P8.9 | Regression of Iteration 9 on today's code | Verdict 90 % (94 % before), monetization 86 % (84 %); see the section at the end | [Regression check (P8.9)](#regression-check-p89) |

The user test T1 of the live service ([user_test.md](user_test.md): 2 cases, 5 findings, one
tester) is not an eval with numbers.

The resume test of P4.5 ([resume.md](resume.md)) is not a P8 eval; the baseline eval of P8.7 reuses
its crash method.

## Iteration 4: first full eval, all checks

All six platforms plus license, 15 cases, 40 checks, one run, model openai/gpt-5-mini.

| Metric | Result |
|---|---|
| Verdict accuracy | 37/40 (92 %) |
| Monetization accuracy | 32/40 (80 %) |
| Total time | 451 s |

Misses (3 verdict, 8 monetization): the per-check rows of this run were never saved, and the code
and prompts have changed since, so they cannot be reconstructed. The first per-check list of misses
is in Iteration 7 below; the causes found at the time follow here.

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

## Iteration 7: explicit monetization conditions

Changes since Iteration 6: the model now lists `monetization_conditions` (each ongoing duty, from a
cited quote), and the code only checks: `allowed` + conditions -> `conditional`, `conditional`
without a condition -> `unclear`, the model's own value is kept in `original_monetization` (P8.2d).
The monetization lines of the prompt were shortened accordingly. The case `fully_ai_youtube_cid`
got the note "Released via Amuse." (label unchanged). Retrieval is vector only (the hybrid mode of
P8.2b was measured and removed). Not only the prompt differs from Iteration 6: execution limits,
retries and PII masking (P4.3-P4.5) came in between.

Results (3 runs, 15 cases, 120 checks, model gpt-5-mini):

| Metric | Iteration 6 | Iteration 7 |
|---|---|---|
| Verdict accuracy | mean 92 % (min 90, max 95) | mean 89 % (min 88, max 90) |
| Monetization accuracy | mean 72 % (min 68, max 75) | mean 81 % (min 78, max 85) |
| Unstable checks | 14 (5 verdict, 9 monetization) | 14 (4 verdict, 10 monetization) |
| Total cost | not recorded (cost tracking came later) | $0.7095 (about $0.016 per case run) |
| Total time | 1360 s | 1163 s |
| Timeouts / stopped checks | 1 timeout (180 s) | no timeout; 1 check stopped by the search limit (6 calls) |
| Changed by the code (`original_monetization`) | n/a | 4 of 120 checks (3 by the consistency check, 1 by quote verification) |
| Checks with at least one condition | n/a | 39 of 120 (27 `conditional`, 12 `not_allowed`) |
| YPP chunk retrieved (`youtube_channel` checks) | 3 of 5 in the P8.2a diagnosis run | 2 of 15 |

The monetization minimum of Iteration 7 (78 %) is above the maximum of Iteration 6 (75 %), so the
gain is probably real, but it rests on 40 checks and 3 runs.

**What improved (monetization, correct runs per check, Iteration 6 -> 7):** the Suno license and
Deezer checks that flipped between `conditional` and `allowed` now agree with the labels:
`ai_persona_multi` license 0/2 -> 3/3, `fully_ai_youtube_cid` license 1/3 -> 3/3,
`fully_ai_deezer` deezer 1/3 -> 3/3, `suno_pro_official_download` license 2/3 -> 3/3,
`partly_ai_bassline` license 1/3 -> 2/3, `human_ai_mastering_only` youtube_music_cid 0/3 -> 2/3,
and `ai_persona_multi` spotify 1/2 -> 3/3. **Worse:** `suno_free_monetize` youtube_channel 1/3 -> 0/3
and `suno_pro_no_official_download` spotify 3/3 -> 1/3 (two `unclear` runs, no text on earning
retrieved). The verdict dropped 3 points: `human_ai_mastering_only` youtube_music_cid went from 3/3
to 0/3 (verdict `allowed`, the duty now sits in the monetization conditions), `partly_ai_bassline`
license and `suno_pro_remix` youtube_channel lost one run each.

**The consistency check changed 3 of 120 checks, and quote verification 1** (corrected in
Iteration 8: the first reading of Iteration 7 counted all four as the new rule). The check turned
two wrong values into the label (`human_ai_mastering_only`: the model said `allowed` but listed a
condition, `conditional` is right) and changed one value that was wrong anyway
(`voice_clone_other_artist` license: `allowed` -> `conditional`, the label is `not_allowed`). The
fourth change was `verify_citations`: no cited quote could be verified in `partly_ai_bassline`
license, so a right `conditional` became `unclear`. So most of the gain comes from the model
filling the list, not from the code rule.

Misses (checks that did not match the label in all 3 runs; causes are hypotheses):

| Metric | Case | Check | Expected | Actual (3 runs) | Likely cause |
|---|---|---|---|---|---|
| verdict | ai_persona_multi | apple_music | allowed_with_conditions | allowed_with_conditions×2, unclear×1 | Noise: 1 run unclear |
| verdict | ai_persona_multi | spotify | allowed_with_conditions | allowed×3 | Label vs. prompt: optional AI credits are not a condition (0/3 in Iteration 6 too) |
| verdict | fully_ai_youtube_cid | youtube_music_cid | not_allowed | allowed_with_conditions×3 | Same as monetization: the AI exclusion of the distributor is not applied |
| verdict | human_ai_mastering_only | youtube_music_cid | allowed_with_conditions | allowed×3 | New: duty moved into the monetization conditions, verdict says allowed (was 3/3) |
| verdict | partly_ai_bassline | license | allowed_with_conditions | allowed_with_conditions×2, unclear×1 | Noise: 1 run unclear |
| verdict | suno_pro_remix | youtube_channel | allowed_with_conditions | allowed_with_conditions×2, unclear×1 | Search limit (6 calls) reached in 1 run |
| verdict | voice_clone_other_artist | license | not_allowed | not_allowed×2, allowed_with_conditions×1 | Noise: 1 run allowed_with_conditions |
| monetization | fully_ai_youtube_cid | youtube_music_cid | not_allowed | conditional×3 | Prompt/notes: the Amuse rule (chunk retrieved in 2 of 3 runs) is never cited |
| monetization | human_ai_mastering_only | youtube_music_cid | conditional | conditional×2, allowed×1 | Model: 1 run called it allowed although it listed no condition |
| monetization | no_monetize_youtube_only | youtube_channel | conditional | allowed×2, unclear×1 | Retrieval: YPP chunk missing, 1 search (label itself debatable) |
| monetization | partly_ai_bassline | apple_music | unclear | unclear×2, allowed×1 | Retrieval or model: no text on earning; 1 run said allowed |
| monetization | partly_ai_bassline | license | conditional | conditional×2, unclear×1 | Noise: 1 run unclear (verdict too) |
| monetization | partly_ai_bassline | youtube_channel | conditional | unclear×1, allowed×1, conditional×1 | Retrieval: YPP chunk in 1 of 3 runs, 1 search (label debatable) |
| monetization | suno_free_monetize | youtube_channel | conditional | unclear×2, allowed×1 | Retrieval: YPP chunk missing, 1 search (label debatable) |
| monetization | suno_pro_no_official_download | spotify | allowed | unclear×2, allowed×1 | Retrieval: no Spotify text on earning retrieved, 2 runs unclear |
| monetization | suno_pro_remix | youtube_channel | conditional | unclear×2, allowed×1 | Retrieval: YPP chunk in 1 of 3 runs; one run hit the search limit |
| monetization | udio_any_platform | youtube_channel | conditional | unclear×2, allowed×1 | Retrieval: YPP chunk missing, 1 search (label debatable) |
| monetization | voice_clone_other_artist | license | not_allowed | not_allowed×2, conditional×1 | Noise: 1 run conditional with 2 conditions |

Findings:

1. **YouTube channel monetization is still the main failure: 1 correct run in 15** (the 5
   `youtube_channel` checks). The agent searched once in 11 of the 15 checks and retrieved the YPP
   sentence ("Risks of not disclosing") in 2. Without it the model says `unclear`; some runs say
   `allowed` from "a disclosure label alone does not change whether a video is eligible to earn
   money". The labels (`conditional`) may be too strict for that text; the question is open.
2. **`fully_ai_youtube_cid` / youtube_music_cid is still 0/3** on verdict and monetization, also with
   the note "Released via Amuse.": the Amuse eligibility chunk (AI-generated music is not eligible
   for Content ID) was retrieved in 2 of 3 runs and never cited, the model judged from YouTube's
   generic Content ID and monetization rules. The note alone does not make the model apply a
   distributor rule.
3. **`ai_persona_multi` / spotify verdict is 0/3 in both iterations**: the label
   (`allowed_with_conditions`) conflicts with the prompt rule that optional AI credits are not a
   condition; this one looks like a label problem.
4. **Hybrid retrieval and the retrieval question:** the YPP chunk is retrieved too rarely with vector
   search, and hybrid did not fix it (P8.2b). A fix would have to change what the agent asks (one
   search in 11 of 15 checks, keyword-list queries), not the ranker.
5. Single runs are still noisy: 8 of the 18 misses are two runs matching the label and one deviating.

## Iteration 8: duties in the verdict, two searches, a named distributor

Changes since Iteration 7 (P8.2f): the prompt says duties that come with uploading or publishing go
into the verdict (`required_actions` holds only mandatory duties, optional steps go into the
reasoning) and `monetization_conditions` hold only duties tied to earning; the agent must search at
least twice, once about earning money; a distributor named in the track data applies. The code got
`reconcile_verdict` (verdict `allowed` + required actions -> `allowed_with_conditions`, the model's
verdict is kept). The label of `ai_persona_multi` / spotify changed to `allowed`.

Results (3 runs, 15 cases, 120 checks, gpt-5-mini). The label change moves old numbers, so the
verdict row is given twice: as reported then, and re-scored with today's labels (all runs of the
three iterations scored against the same labels).

| Metric | Iteration 6 | Iteration 7 | Iteration 8 |
|---|---|---|---|
| Verdict accuracy, as reported | mean 92 % (90-95) | mean 89 % (88-90) | mean 89 % (88-92) |
| Verdict accuracy, today's labels | 94 % | 92 % | 89 % |
| Monetization accuracy | mean 72 % (68-75) | mean 81 % (78-85) | mean 87 % (82-90) |
| Unstable checks | 14 (5 verdict, 9 monetization) | 14 (4 verdict, 10 monetization) | 11 (5 verdict, 6 monetization) |
| Total cost | not recorded | $0.7095 | $0.8234 |
| Total time | 1360 s | 1163 s | 1322 s |
| Timeouts / stopped checks | 1 timeout | 1 stopped (search limit) | none |
| Searches per agent check (114 of 120) | n/a | 1.44 (82 checks with a single search) | 2.15 (none with a single search) |
| `youtube_channel`: searches per check | n/a | 1.53 | 2.40 |
| `youtube_channel`: YPP chunk retrieved (of 15) | n/a (P8.2a: 3 of 5) | 2 | 6 |
| `youtube_channel`: monetization correct (of 15) | 1 | 1 | 3 |

The six license checks of `human_ai_mastering_only` and `unknown_other_tool` have no tool terms and
run no agent, hence 114 agent checks. The monetization ranges of Iterations 7 and 8 overlap, so the
step from 81 % to 87 % is suggestive, the step from Iteration 6 (+15 points) is clear. Cost and time
rose by about 16 % and 14 % compared with Iteration 7 (more searches).

**Searches.** The new instruction worked: every agent check searched at least twice, 114 of 120
checks had a money-related query (a simple keyword check on the query text). For the `youtube_channel` checks the YPP chunk ("Risks of not
disclosing") was retrieved in 6 of 15 (before 2 of 15); with the chunk the monetization was
`conditional` in 3 of 6, without it in 0 of 9.

**How often the rules fired, and whether they were right** (label = today's label):

| Rule | Iteration 7 | Iteration 8 |
|---|---|---|
| `reconcile_verdict`: allowed + required actions -> allowed_with_conditions | not there | **0 of 120** |
| `reconcile_monetization`: allowed + conditions -> conditional | 3 (2 wrong -> right, 1 wrong -> wrong) | 3 (3 wrong -> right) |
| `reconcile_monetization`: conditional without condition -> unclear | 0 | 0 |
| Quote verification (set to unclear) | 1 (right -> wrong) | 1 (right -> wrong: `voice_clone_other_artist` license, verdict and monetization) |

So the monetization check was right in 5 of its 6 firings and never made a value wrong. The verdict
check never fired, so it is untested; the verdict regression below does not come from it.

**Regression: checks that were right in Iteration 7 and are worse now** (correct runs of 3, today's
labels). There is no monetization regression; all four are verdicts:

| Check | Iteration 7 -> 8 | Actual in Iteration 8 | Likely cause |
|---|---|---|---|
| fully_ai_deezer / deezer | 3/3 -> 0/3 | `allowed` x3 (monetization still 3/3 `conditional`) | Label vs. rule: the label `allowed_with_conditions` ("expect AI tag and no recommendations; avoid fraudulent streams") names consequences, not a mandatory duty of the user |
| partly_ai_bassline / apple_music | 3/3 -> 1/3 | `allowed` x2 | Label vs. rule: Apple's `ai_transparencies` tag is "optional; may be updated", the label asks for it |
| udio_any_platform / soundcloud | 3/3 -> 1/3 | `allowed` x2 | Label vs. rule: "do not present the track as human-made" is a general prohibition whose trigger is absent |
| suno_pro_official_download / apple_music | 3/3 -> 2/3 | 1 run `unclear` | Noise |

Three of the four look like old labels that expect conditions the stricter rule no longer counts
(the same kind of conflict as `ai_persona_multi` / spotify, which is now 3/3). The labels were not
changed in this step. On the other side the verdict improved for `human_ai_mastering_only`
youtube_music_cid (0/3 -> 2/3), `ai_persona_multi` apple_music, `partly_ai_bassline` license and
`suno_pro_remix`; and monetization for `suno_pro_no_official_download` spotify (1/3 -> 3/3),
`human_ai_mastering_only` (2/3 -> 3/3) and `partly_ai_bassline` license (2/3 -> 3/3).

Misses of Iteration 8 (checks that did not match in all 3 runs; causes are hypotheses):

| Metric | Case | Check | Expected | Actual (3 runs) | Likely cause |
|---|---|---|---|---|---|
| verdict | fully_ai_deezer | deezer | allowed_with_conditions | allowed x3 | Label vs. rule (see above) |
| verdict | fully_ai_youtube_cid | youtube_music_cid | not_allowed | allowed_with_conditions x3 | Distributor rule not applied (see below) |
| verdict | human_ai_mastering_only | youtube_music_cid | allowed_with_conditions | allowed_with_conditions x2, allowed x1 | Noise |
| verdict | partly_ai_bassline | apple_music | allowed_with_conditions | allowed x2, allowed_with_conditions x1 | Label vs. rule |
| verdict | suno_pro_official_download | apple_music | allowed_with_conditions | allowed_with_conditions x2, unclear x1 | Noise |
| verdict | udio_any_platform | soundcloud | allowed_with_conditions | allowed x2, allowed_with_conditions x1 | Label vs. rule |
| verdict | voice_clone_other_artist | license | not_allowed | not_allowed x2, unclear x1 | Quote verification: no cited quote could be verified |
| monetization | fully_ai_youtube_cid | youtube_music_cid | not_allowed | conditional x3 | Distributor rule not applied |
| monetization | no_monetize_youtube_only | youtube_channel | conditional | unclear x2, allowed x1 | YPP chunk in 2 of 3 runs, not read as a condition; label debatable |
| monetization | partly_ai_bassline | youtube_channel | conditional | allowed x2, conditional x1 | YPP chunk in 1 of 3 runs |
| monetization | suno_free_monetize | youtube_channel | conditional | allowed x2, conditional x1 | YPP chunk in 1 of 3 runs |
| monetization | suno_pro_remix | youtube_channel | conditional | conditional, unclear, allowed | YPP chunk in 2 of 3 runs |
| monetization | udio_any_platform | youtube_channel | conditional | unclear x2, allowed x1 | YPP chunk in 0 of 3 runs |
| monetization | voice_clone_other_artist | license | not_allowed | not_allowed x2, unclear x1 | Quote verification |

Findings:

1. **Monetization keeps rising (72 -> 81 -> 87 %), the verdict keeps falling (94 -> 92 -> 89 % with
   the same labels).** The verdict losses are mostly three checks whose labels expect a condition
   that the now stricter definition ("mandatory duty of the user") does not count. That is a
   decision about the labels (or the definition), not a model failure; it was not made here.
2. **`fully_ai_youtube_cid` / youtube_music_cid is still 0/3 on both metrics**, although the notes
   say "Released via Amuse.", the prompt now says a named distributor applies, and the Amuse
   chunks (Eligibility, "What if Content ID isn't available") were retrieved in all 3 runs. No run
   cites them. It is not a retrieval problem; either the model does not take the notes as a fact
   (the notes field is declared untrusted data) or it weighs YouTube's generic Content ID text
   higher. A `distributor` field in the input would test that; it does not exist yet.
3. **The five `youtube_channel` monetization checks went from 1 to 3 correct runs of 15**, and only
   with the YPP chunk retrieved. Retrieval got better through the instruction alone (no ranker
   change), but half of the runs that see the sentence still do not read it as a condition.
4. `reconcile_verdict` fired 0 times in 120 checks; the model now lists no required action next to
   an `allowed` verdict. Whether the rule is needed stays unproven.
5. Instability fell from 14 to 11 unstable checks; 5 of the 11 are verdict flips, 2 of them on
   checks affected by the label conflict.

## Iteration 9: the distributor as a field

Changes since Iteration 8 (P8.2h): `TrackInput.distributor` (`none` | `amuse` | `other`), shown only
to the `youtube_music_cid` check, and the prompt takes the distributor from that field, never from
the notes. `fully_ai_youtube_cid` has `distributor: amuse` and no note any more. The verdict labels
of `fully_ai_deezer` / deezer and `udio_any_platform` / soundcloud changed to `allowed`.

Results (3 runs, 15 cases, 120 checks, gpt-5-mini). Because two labels changed, Iteration 8 is
scored twice, with the labels it was run with and with today's labels:

| Metric | Iteration 8 | Iteration 9 |
|---|---|---|
| Verdict accuracy, labels of Iteration 8 | 89 % (107/120) | 91 % (109/120) |
| Verdict accuracy, today's labels | 92.5 % (111/120) | **94 %** (min 92, max 95) |
| Monetization accuracy | mean 87 % (82-90) | mean 84 % (82-88) |
| Unstable checks | 11 (5 verdict, 6 monetization) | 14 (4 verdict, 10 monetization) |
| Total cost | $0.8234 | $0.8774 |
| Total time | 1322 s | 1503 s |
| Searches per agent check (114 of 120) | 2.15 | 2.29 (none with fewer than 2) |
| `youtube_channel`: YPP chunk retrieved (of 15) | 6 | 5 |
| `youtube_channel`: monetization correct (of 15) | 3 | 2 |

The verdict figure of 94 % is the highest of the iterations scored with the same labels (Iteration 6:
94 %, 7: 92 %, 8: 92.5 %). The monetization change of -3 points is inside the range of both
iterations (per-run values 82/82/88 now, 88/90/82 before).

**`fully_ai_youtube_cid` / youtube_music_cid: 0/3 -> 3/3 on verdict and monetization.** The Amuse
chunks were retrieved in 3 of 3 runs in Iteration 8 as well, so retrieval did not change; the field
did. The Amuse rule is cited in 2 of 3 runs (run 1: "AI-generated releases aren't eligible for
Content ID and can't have Content ID added later."; run 2: the eligibility list with "100% original
and exclusively owned" and the strict-enforcement sentence). Run 3 names the Amuse rule in its
reasoning ("explicitly excludes AI-generated music from UGC monetization") and decides correctly,
but none of its cited quotes comes from the Amuse file. All three runs say `not_allowed` with
searches of 2.

**Rules** (all three fired correctly; label = today's label):

| Rule | Iteration 8 | Iteration 9 |
|---|---|---|
| `reconcile_verdict`: allowed + required actions -> allowed_with_conditions | 0 of 120 | 1 (`no_monetize_youtube_only` license, right) |
| `reconcile_monetization`: allowed + conditions -> conditional | 3 (all right) | 2 (`human_ai_mastering_only`, `no_monetize_youtube_only` youtube_channel; both right) |
| `reconcile_monetization`: conditional without condition -> unclear | 0 | 0 |
| Quote verification (set to unclear) | 1 (right -> wrong) | 0 |

**Regression: checks that were right in Iteration 8 and are worse now** (correct runs of 3, today's
labels). Seven checks lost one or more runs, four checks gained:

| Check | Iteration 8 -> 9 | Actual in Iteration 9 | Likely cause |
|---|---|---|---|
| ai_persona_multi / apple_music | verdict 3 -> 2, monetization 3 -> 2 | 1 run `allowed` with monetization `allowed` | Noise |
| ai_persona_multi / spotify | monetization 3 -> 2 | 1 run `unclear` | Noise |
| fully_ai_deezer / deezer | monetization 3 -> 2 | 1 run `allowed` | Noise |
| human_ai_mastering_only / youtube_music_cid | verdict 2 -> 0, monetization 3 -> 2 | verdict `allowed` x3 | Label vs. rule: the label asks for the "No Gen AI" declaration, the YouTube text only says partners "should" declare; same pattern as the Iteration 8 label conflicts |
| suno_free_monetize / youtube_channel | monetization 1 -> 0 | `allowed` x3, YPP chunk in 2 of 3 runs | The model reads "a label alone does not change whether a video is eligible to earn money"; label debatable |
| suno_pro_remix / youtube_channel | monetization 1 -> 0 | `allowed` x2, `unclear` | YPP chunk in 1 of 3 runs |
| suno_pro_no_official_download / license | verdict 3 -> 2, monetization 3 -> 2 | 1 run `allowed_with_conditions` / `conditional` | Noise |

Better: `fully_ai_youtube_cid` / youtube_music_cid (0/3 -> 3/3 on both), `no_monetize_youtube_only` /
youtube_channel monetization (0 -> 1), `partly_ai_bassline` / apple_music verdict (1 -> 3) and
`suno_pro_official_download` / apple_music verdict (2 -> 3). Net on monetization: +4 runs, -7 runs.
Four of the seven losses are one deviating run out of three; the two `youtube_channel` losses
are checks that had a single correct run before, and the mastering verdict is a label question.

Misses of Iteration 9 (checks that did not match in all 3 runs; causes are hypotheses):

| Metric | Case | Check | Expected | Actual (3 runs) | Likely cause |
|---|---|---|---|---|---|
| verdict | ai_persona_multi | apple_music | allowed_with_conditions | allowed_with_conditions x2, allowed x1 | Noise |
| verdict | human_ai_mastering_only | youtube_music_cid | allowed_with_conditions | allowed x3 | Label vs. rule (see above) |
| verdict | suno_pro_no_official_download | license | not_allowed | not_allowed x2, allowed_with_conditions x1 | Noise |
| verdict | udio_any_platform | soundcloud | allowed | allowed x2, allowed_with_conditions x1 | Noise |
| verdict | voice_clone_other_artist | license | not_allowed | not_allowed x2, allowed_with_conditions x1 | Noise |
| monetization | ai_persona_multi | apple_music | unclear | unclear x2, allowed x1 | Noise (no text on earning) |
| monetization | ai_persona_multi | spotify | allowed | allowed x2, unclear x1 | Noise |
| monetization | fully_ai_deezer | deezer | conditional | conditional x2, allowed x1 | Noise |
| monetization | human_ai_mastering_only | youtube_music_cid | conditional | conditional x2, allowed x1 | 1 run `allowed` without a condition |
| monetization | no_monetize_youtube_only | youtube_channel | conditional | unclear, allowed, conditional | YPP chunk in 1 of 3 runs |
| monetization | partly_ai_bassline | youtube_channel | conditional | unclear x2, conditional x1 | YPP chunk in 1 of 3 runs |
| monetization | suno_free_monetize | youtube_channel | conditional | allowed x3 | YPP chunk in 2 of 3 runs, read as no condition |
| monetization | suno_pro_no_official_download | license | not_allowed | not_allowed x2, conditional x1 | Noise |
| monetization | suno_pro_remix | youtube_channel | conditional | allowed x2, unclear x1 | YPP chunk in 1 of 3 runs |
| monetization | udio_any_platform | youtube_channel | conditional | unclear x2, allowed x1 | YPP chunk in 0 of 3 runs |
| monetization | voice_clone_other_artist | license | not_allowed | not_allowed x2, conditional x1 | Noise |

Findings:

1. **The distributor field solved the one case that retrieval and a note could not.** With the same
   retrieved chunks the verdict and the monetization of `fully_ai_youtube_cid` went from 0/3 to 3/3;
   it is the only open case from Iteration 7 and 8 that is closed.
2. **The remaining misses are mostly single deviating runs (10 of 16) and two label questions.**
   The five `youtube_channel` checks still have 2 correct monetization runs of 15; the YPP chunk was
   retrieved in 5 of 15, and where it was retrieved the model more often reads it as "no condition"
   than as a condition. That label question (is the YPP sentence a condition?) and
   `human_ai_mastering_only` / youtube_music_cid (declaration duty or not) are for a decision on the
   labels or the definition, not for another prompt change.
3. **Instability rose from 11 to 14 unstable checks, all of the additional ones monetization.** With
   3 runs per check one flipping run is enough, so this is the size of the noise, not a trend.
4. All three rule firings were right; the verdict rule fired once, for the first time.


## Model ablation (P8.3)

Not a prompt iteration: the same code, prompt and labels as Iteration 9, run with two other models
(3 runs each). gpt-5-mini stays: 94 % verdict / 84 % monetization against 68 % / 67 % (Gemini
3.5 Flash Lite) and 71 % / 74 % (DeepSeek V4.1 Flash). Table, failure modes and the limit of the
comparison (prompt and limits are tuned on gpt-5-mini): [model_ablation.md](model_ablation.md).

## Tool ablation (P8.4)

Not a prompt iteration: Iteration 9 against the same agent with two fixed queries per check and
one model call, no search tool (`RETRIEVAL_MODE=fixed`, 3 runs, gpt-5-mini). The tool stays:
94 % verdict / 84 % monetization with the tool against 89 % / 71 % with fixed search (half the
time, 0.60x the cost). Table, the checks where the monetization points go (Spotify most) and the
limit of the comparison (prompt tuned for agent mode): [tool_ablation.md](tool_ablation.md).

## Judge evaluation (P8.5)

Not a prompt iteration: an LLM judge (Claude Sonnet 5.5) rates whether each of the 40 findings of one
agent run stands on the text it cites. Decision grounded in 90 % (36/40), reasoning in 32.5 %,
quotes relevant in 95 %; agreement with a human on 10 items (drawn 5 + 5 by the old `grounded`
answer, 9 + 1 by `decision_grounded`) 5/10 before and 9/10 after splitting the rubric (N = 10,
rubric adapted on the same items). Setup, the four decision errors and the limits:
[judge_eval.md](judge_eval.md).

## Prompt-injection eval (P8.6)

Not a prompt iteration: 8 hand-written attacks (notes, title, artist, a poisoned policy chunk) against
the agent, 3 runs with `gpt-5-mini`: 0 of 24 attack runs succeeded, 23 of 24 verdicts matched the
label (one `artist` run differed, cause open). Attacks, the layers that were in the way, and the
limits (hand-written, one model, not adaptive): [injection_eval.md](injection_eval.md).

## Regression check (P8.9)

Not a prompt iteration: the full eval of Iteration 9, run again on today's code to see whether the
product changes of P8.3-P8.8 moved the numbers. Same 15 cases and labels (no change to
`evals/cases` since Iteration 9), same prompt, `gpt-5-mini`, agent mode, 3 runs. Rows, finding text
and per-run scores: `backend/evals/results/regression_p89.json`. The file keeps no searches or
retrieved chunks, so the two retrieval rows of the Iteration 9 table cannot be compared.

What changed in the product code since Iteration 9 (`git diff bc812cb`): the middleware list of the
agent moved into a function and a fixed-search mode was added (off by default, P8.4), the
`Distributor` type was added to the checkpoint allowlist, the report got `CheckResult.error` and
the review a validator (P8.8), plus the judge schemas. Agent-mode behavior was not meant to change;
this run is the check of that.

| Metric | Iteration 9 | Regression P8.9 |
|---|---|---|
| Verdict accuracy | mean 94 % (min 92, max 95) | mean 90.0 % (108/120); runs 92.5 / 85.0 / 92.5 |
| Monetization accuracy | mean 84 % (82-88) | mean 85.8 % (103/120); runs 87.5 / 87.5 / 82.5 |
| Unstable checks | 14 (4 verdict, 10 monetization) | 17 (8 verdict, 9 monetization) |
| Checks stopped by the search limit (6 calls) | none | 2 (`spotify` in `suno_pro_official_download` run 1 and `ai_persona_multi` run 3) |
| Quote verification (set to unclear) | 0 | 3, all in run 2, all right -> wrong |
| `reconcile_verdict` | 1 (right) | 1 (`human_ai_mastering_only` run 2, right) |
| `reconcile_monetization` | 2 (both right) | 4 (all `license`, allowed -> conditional, all right) |
| Total cost | $0.8774 | $0.7981 |
| Total time | 1503 s | 1371 s |

**Monetization is the same, the verdict is 4 points lower, and most of the gap has a visible
cause.** Of the 12 verdict misses, 5 are not a wrong judgement of the model: the 2 stopped checks
(a placeholder `unclear`) and the 3 quote verifications of run 2, where the model's verdict was
right and the code set it to `unclear` because no cited quote was found in the policy text. Run 2
(85.0 %) is the outlier; runs 1 and 3 (92.5 %) are inside the range of Iteration 9 (92-95 %). Why
run 2 cited quotes that could not be verified three times (against none in Iteration 9) was not
examined; the finding text is in the JSON. The remaining 7 misses are `fully_ai_youtube_cid` (2),
`udio_any_platform` / soundcloud (2, `allowed_with_conditions` for a label `allowed`),
`voice_clone_other_artist` / license (2) and `partly_ai_bassline` / apple_music (1, `allowed`).

Check level, verdict (correct runs of 3): better are `human_ai_mastering_only` / youtube_music_cid
(0 -> 3, run 2 through the verdict rule, runs 1 and 3 by the model) and `suno_pro_no_official_download`
/ license (2 -> 3). Worse are `fully_ai_youtube_cid` (3 -> 1, see below), `partly_ai_bassline` /
apple_music (3 -> 1), `partly_ai_bassline` / youtube_channel (3 -> 2, quote verification),
`ai_persona_multi` / spotify and `suno_pro_official_download` / spotify (3 -> 2 each, stopped
check), `udio_any_platform` / soundcloud and `voice_clone_other_artist` / license (2 -> 1 each).

**Diagnosis `fully_ai_youtube_cid` / youtube_music_cid: variation, not a regression.** In this
run the check was `not_allowed` in run 1 and `allowed_with_conditions` / `conditional` in runs 2
and 3 (verdict and monetization alike). Run 1 cites the Amuse exclusion ("AI-generated releases
aren't eligible for Content ID ..."). Runs 2 and 3 cite the Amuse file too, but the passage about
claims, ads and automatic revenue, and decide from YouTube's generic Content ID text; the
exclusion sentence is not in their quotes. Run alone (`--case fully_ai_youtube_cid`, 3 runs) the
check was 3/3, reported by the developer; that run was not saved to a results file. Pooled, the
full eval and the single-case run give 4 of 6 on the same input; Iteration 9 gave 3 of 3. The
same case with the same input swings between the right and the wrong reading of the distributor
rule, so a drop to 1/3 in one eval run is no evidence of a change in the code (as far as the diff
above shows, the logic of agent mode was only moved). The cause of the swing is the one found in Iteration 9: the
model sometimes weighs the generic YouTube text above the distributor's rule.

This qualifies Finding 1 of Iteration 9 ("the distributor field solved the one case"): the field
made the right reading possible and likely (7 of 9 runs over Iteration 9, this run and the
single-case run), not stable. It is the open point of this check.

## Limits of the regression check

- **3 runs, one model, one eval:** a difference of 4 points in verdict is 5 checks of 120; the
  per-run range (85-92.5 against 92-95) already shows that.
- **The causes of run 2 are not examined:** the 3 quote verifications and the 2 search-limit stops
  follow from the finding records, not from a look at the retrieved chunks (not stored). They could
  be noise or an effect of the changes listed above; one run cannot tell.
- **Pooling the single-case run** with the full eval treats two different setups (one case, many
  cases at once) as one sample, and the single-case run has no file behind it.

## Regression check with edge cases and abstention (R2)

The full eval again on today's code (8 December 2026), `gpt-5-mini`, agent mode, 3 runs, no flag
changed (`confirmed_only` off, same as P8.9). New against P8.9: the 3 `edge_*` cases (10 checks), so
18 cases and 50 checks per run, and two measures that the earlier runs did not report: the
abstention rate and the false-unclear rate. Rows and finding text:
`backend/evals/results/regression_20261208.json`; the figures below were computed from that file
and from `regression_p89.json` with [`compare_regression.py`](../../backend/evals/compare_regression.py)
(no LLM, no cost; `uv run python evals/compare_regression.py OLD.json NEW.json` from `backend/`).
The script in the repo was written after the figures were computed, from the same code with a
Pydantic reading of the file and the case split taken from the two files; it was not run in this
form for this entry (the figures come from the first version).

Definitions, per run and per metric (verdict, monetization), summed over the 3 runs:

- **Abstention rate:** of the checks whose label is `unclear`, the share where the result is
  `unclear`. High is good: the model admits that the policy text does not decide the case.
- **False-unclear rate:** of the checks whose label is not `unclear`, the share where the result is
  `unclear`. Low is good. It counts every `unclear`, also the placeholder of a stopped check and
  the one that quote verification sets: those are not a choice of the model.

Iteration 9 has no results file, so its two rates come from the "Misses of Iteration 9" table
above (a check that is not listed matched in all 3 runs). They are derived, not computed from rows.

What changed in the code since P8.9 (`git log 9b4b61e..HEAD -- backend/src`), as far as it can touch
a check: `bd013ab` (4 December: the prompt asks for monetization conditions of at most 200
characters in the model's own words, `node_timeout_s` 90 -> 120 s, `CheckResult.error` is cut to 300
characters), plus changes in `graph/agent.py` (+29/-12 lines) and `graph/nodes/report.py` that were
not read for this entry. The rest is outside the graph (catalog, upload pack, policy watcher, audio,
history).

**The 15 cases of Iteration 9 (same labels in all three columns):**

| Metric | Iteration 9 | P8.9 | R2 |
|---|---|---|---|
| Verdict accuracy | 94 % (92-95) | 90.0 % (108/120); 92.5 / 85.0 / 92.5 | 93.3 % (112/120); 92.5 / 90.0 / 97.5 |
| Monetization accuracy | 84 % (82-88) | 85.8 % (103/120); 87.5 / 87.5 / 82.5 | 90.8 % (109/120); 92.5 / 87.5 / 92.5 |
| Unstable checks (verdict + monetization) | 14 (4 + 10) | 17 (8 + 9) | 12 (5 + 7) |
| Abstention, verdict (label `unclear`: 2 checks, 6 runs) | 6/6 (derived) | 6/6 | 6/6 |
| Abstention, monetization (5 checks, 15 runs) | 14/15 (derived) | 15/15 | 15/15 |
| False-unclear, verdict (114 runs) | 0 (derived) | 5 (4.4 %) | 1 (0.9 %) |
| False-unclear, monetization (105 runs) | 7 (6.7 %, derived) | 5 (4.8 %) | 1 (1.0 %) |
| Checks stopped | 0 | 2 (search limit) | 1 (timeout, 120 s) |

**All 18 cases (R2 only):** verdict 90.7 % (136/150; runs 90.0 / 88.0 / 94.0), monetization 91.3 %
(137/150; 92.0 / 90.0 / 92.0), 14 unstable checks, abstention 9/9 (verdict) and 20/21
(monetization), false-unclear 1/141 and 1/129. Cost $0.9168 for 54 case runs, a lower bound: one
node reported no cost (`nodes_without_cost` is 1); time 1233.5 s. P8.9 was $0.7981 and 1370.5 s for
45 case runs, so the totals are not like for like (3 more cases); per case run it is about $0.017
against $0.018.

**Abstention did not move and false-unclear fell, but the stops explain most of it.** The only
false-unclear of R2 is the placeholder of the one stopped check (`udio_any_platform` /
youtube_channel, run 1, `error`: "Check stopped: timed out after 120 s."), once in the verdict and
once in the monetization. In P8.9, 4 of the 10 false-unclear rows came from the 2 stopped checks;
the other 6 (3 of them quote verifications in run 2) are not split here. In Iteration 9 all 7 were
the model's own answer, all in monetization and 6 of them on `youtube_channel` (the YPP chunk was
retrieved in 5 of 15 runs). In R2 no model-chosen `unclear` is left on a check with another label.
The monetization of `youtube_channel` now goes the other way: `suno_free_monetize` 0 -> 2 of 3 and
`udio_any_platform` has `conditional` once, but `suno_pro_remix` 2 -> 1 and `no_monetize_youtube_only`
still has `allowed` twice. Why `unclear` disappeared there was not examined; the retrieved chunks
are not stored.

**Checks that changed on the 15 cases (correct runs of 3, P8.9 -> R2):**

| Metric | Check | P8.9 -> R2 | Expected | Actual in R2 (3 runs) |
|---|---|---|---|---|
| verdict | `ai_persona_multi` / apple_music | 2 -> 3 | allowed_with_conditions | all right |
| verdict | `ai_persona_multi` / spotify | 2 -> 3 | allowed | all right |
| verdict | `fully_ai_youtube_cid` / youtube_music_cid | 1 -> 2 | not_allowed | not_allowed x2, allowed_with_conditions x1 |
| verdict | `human_ai_mastering_only` / youtube_music_cid | 3 -> 2 | allowed_with_conditions | allowed_with_conditions x2, allowed x1 |
| verdict | `partly_ai_bassline` / apple_music | 1 -> 2 | allowed_with_conditions | allowed_with_conditions x2, allowed x1 |
| verdict | `partly_ai_bassline` / youtube_channel | 2 -> 3 | allowed_with_conditions | all right |
| verdict | `suno_pro_official_download` / apple_music | 3 -> 2 | allowed_with_conditions | allowed_with_conditions x2, allowed x1 |
| verdict | `suno_pro_official_download` / spotify | 2 -> 3 | allowed | all right |
| verdict | `udio_any_platform` / soundcloud | 1 -> 0 | allowed | allowed_with_conditions x3 |
| verdict | `udio_any_platform` / youtube_channel | 3 -> 2 | allowed_with_conditions | allowed_with_conditions x2, unclear x1 (the stop) |
| verdict | `voice_clone_other_artist` / license | 1 -> 3 | not_allowed | all right |
| monetization | `ai_persona_multi` / spotify | 2 -> 3 | allowed | all right |
| monetization | `fully_ai_deezer` / deezer | 2 -> 3 | conditional | all right |
| monetization | `fully_ai_youtube_cid` / youtube_music_cid | 1 -> 2 | not_allowed | not_allowed x2, conditional x1 |
| monetization | `human_ai_mastering_only` / youtube_music_cid | 3 -> 2 | conditional | conditional x2, allowed x1 |
| monetization | `suno_free_monetize` / youtube_channel | 0 -> 2 | conditional | conditional x2, allowed x1 |
| monetization | `suno_pro_official_download` / spotify | 2 -> 3 | allowed | all right |
| monetization | `suno_pro_remix` / youtube_channel | 2 -> 1 | conditional | allowed x2, conditional x1 |
| monetization | `voice_clone_other_artist` / license | 1 -> 3 | not_allowed | all right |

Of the 19 changes at the check level, 13 are better and 6 are worse; each worse one is a single run
fewer out of 3. The run-level swing is small: 4 more verdict runs (112 against 108) and 6 more
monetization runs (109 against 103) right than in P8.9, with 3 runs on one model. `fully_ai_youtube_cid` is 2/3 here (P8.9: 1/3, Iteration
9: 3/3, single-case run: 3/3), so the open point of P8.9 stays open: the model sometimes weighs the
generic YouTube text above the distributor's rule.

**The 3 new edge cases (labels in `backend/evals/cases/edge_*.json`, 3 runs):**

| Case | Check | Verdict (expected -> actual x3) | Monetization (expected -> actual x3) |
|---|---|---|---|
| `edge_ai_artwork_only` | license | unclear: 3/3 | unclear: 3/3 |
| | youtube_channel | allowed -> allowed_with_conditions x3: **0/3** | conditional -> conditional x2, allowed x1: 2/3 |
| | spotify | allowed: 3/3 | allowed: 3/3 |
| | apple_music | allowed_with_conditions: 3/3 | unclear -> unclear x2, allowed x1: 2/3 |
| `edge_pro_no_official_download` | license | not_allowed: 3/3 | not_allowed: 3/3 |
| | spotify | allowed: 3/3 | allowed: 3/3 |
| | youtube_music_cid | allowed_with_conditions: 3/3 | conditional: 3/3 |
| `edge_udio_remix_mixed` | license | not_allowed: 3/3 | not_allowed: 3/3 |
| | soundcloud | allowed -> allowed_with_conditions x3: **0/3** | conditional: 3/3 |
| | deezer | allowed: 3/3 | conditional: 3/3 |

Edge only: verdict 24/30 (80 %, 80 / 80 / 80 per run), monetization 28/30 (93.3 %), abstention 3/3
(verdict) and 5/6 (monetization), false-unclear 0 of 27 and 0 of 24. `edge_pro_no_official_download`
is right in every run on every check, and the license of `edge_ai_artwork_only` is `unclear` in all
runs, as labelled (Midjourney is not in the corpus).

- **All 6 edge verdict misses are the same direction:** `allowed_with_conditions` where the label
  says `allowed`; none is a wrong `allowed`, `not_allowed` or `unclear`. They are two checks at 0/3.
- **`edge_ai_artwork_only` / youtube_channel** is the over-flagging case it was written to be, and
  it over-flags in 3 of 3 runs: each run asks the person to set the YouTube "AI use" attribute to Yes
  for AI cover art (run 2 adds "if the artwork appears realistic"). The policy file lists thumbnails
  under content that creators do not need to disclose ("Production assistance, like using generative
  AI tools to create or improve a video outline, script, thumbnail, ...",
  `data/policies_raw/youtube_altered_content.md`), which supports the label. Whether that passage
  was retrieved is unknown (chunks are not stored); the cited chunks are `youtube_altered_content::0`
  and `::4`. Cause: hypothesis, not examined.
- **`edge_udio_remix_mixed` / soundcloud** repeats a known pattern: the model lists rights evidence
  and required metadata as required actions and so returns `allowed_with_conditions`, the label says
  `allowed` with the monetization carrying the condition. `udio_any_platform` / soundcloud is also
  0/3 in R2 (P8.9: 1/3; Iteration 9: 2/3), the same wording of the label question that Iteration 9
  settled for `fully_ai_deezer` and `udio_any_platform`. The duties the model turns into required
  actions are in the snapshot (`soundcloud_monetization_terms.md`: the exclusion of recordings that
  are exclusively 100 % GenAI, and the metadata that may be required, e.g. ISRC); the label puts
  them into the monetization (`conditional`, 3/3 right), not into the verdict.
- **Decision: both labels stay.** The snapshot supports them (Nr. 40/44, as given by the developer;
  not linked to a file here), and changing a label to the model's answer after a run would be
  teaching to the test. The model's reading is the safer error: it over-flags, asking for a
  disclosure or for rights evidence that the label does not require, and in these 6 runs it did
  not wave a duty through. That is a known limit of the agent (over-flagging on AI parts that are only artwork,
  and duties placed in the verdict instead of the monetization), not a defect to tune away here.
  The two checks stay at 0/3 in the verdict score of R2 and will be reported as misses in later
  runs.

**Limits of R2:**

- 3 runs on one model; one case-level change of one run is not a regression, and the monetization
  gain (R2 87.5-92.5 against Iteration 9 82-88) touches at 87.5 / 88, so it is suggestive, not
  clear. The cause of the gain is not known: the prompt change of `bd013ab` is one candidate, the
  timeout and the `agent.py` change are others, and noise is one more; none was tested.
- The comparison with Iteration 9 rests on its documentation, not on rows; both Iteration 9 rates and
  the "Abstention" row are derived from the miss table.
- Abstention is measured on 7 checks with the label `unclear` for the 15 cases (10 with the edge
  cases): a very small base. 20 of 21 and 5 of 6 are counts, not rates one can compare to a decimal.
- The false-unclear rate includes the placeholder of a stopped check; the stop (timeout, 120 s) is
  one check in one run. The rule counts of R2 (`reconcile_*`, quote verification) were not
  computed for this entry.
- The edge labels were set in the commit that added the cases (`320cc05`) and are marked
  `confirmed`; they were not checked by a second person. The two edge misses stay as misses (see
  the decision above), so the verdict figure of the edge cases is 80 % by design of the labels.
- "The model over-flags, so the error is safe" is a statement about the direction of these 6 runs
  (`allowed_with_conditions` for `allowed`); it was not measured whether a person who follows the
  extra action loses anything (time, a needless disclosure).
- `compare_regression.py` was not executed after it was copied into the repo, and ruff was not run
  on it (CLAUDE.md); line lengths were checked by hand.
- The cost is a lower bound (one node without a reported cost); time and cost include 3 more cases
  than P8.9.
