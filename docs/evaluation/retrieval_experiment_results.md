# Retrieval experiment: results

Run on 16 December 2026 on `feat/retrieval-experiment`, following
[retrieval_experiment_plan.md](retrieval_experiment_plan.md) (harness:
[retrieval_harness.md](retrieval_harness.md), pilot: [retrieval_pilot.md](retrieval_pilot.md)).
Raw files: `backend/evals/results/exp/ret-<variant>/` (rows, traces, manifest with the gate decision;
untracked). Tables below are produced by `backend/evals/experiment_tables.py` from those files.

## Result

**No variant passed the gate, so the experiment ends here with a negative result, as the plan
says (stage 4).** No end-to-end run, no RAGAS run and no combined run were made: the plan allows
them for variants that pass, and the combined run needs two. **Recommendation: keep the defaults**
(`RERANK=off`, `REWRITE=off`, `CHUNKING=section`); nothing was changed.

| variant | primary: section hit@3 on H-ret, filtered | gate | for the live app |
|---|---|---|---|
| rerank | 84.3 -> 94.1 (+9.8; 6 gains / 1 losses) | FAIL | no |
| rewrite | 84.3 -> 84.3 (+0.0; 1 gains / 1 losses) | FAIL | no |
| chunk-overlap | 84.3 -> 74.5 (-9.8; 2 gains / 7 losses) | FAIL | yes |
| chunk-heading | 84.3 -> 80.4 (-3.9; 1 gains / 3 losses) | FAIL | yes |
| chunk-semantic | 84.3 -> 39.2 (-45.1; 3 gains / 26 losses) | FAIL | yes |

The gate (fixed in the plan before the first run): gain of at least 8 points on the primary metric
(file+section hit@3, filtered, H-ret) **and** an exact one-sided sign test at 0.05 on the flipped
questions, **and** no loss above 3 points of file hit@3 on any set and mode. Latency does not
block the gate; it sets "for the live app".

- **`rerank` (bge-reranker-v2-m3) is the only variant with a real gain, and it missed the gate by
  one flipped question.** +9.8 points on the primary metric clears the 8, but 6 gains against 1
  loss give p = 0.0625 (7 against 1 gives 0.035, 6 against 0 gives 0.016). It also lost file hit@3
  on the agent set (one question of 10 in filtered mode, two in unfiltered), which the 3-point rule
  turns into a 10 and a 20 point loss. And it is not usable in the live app on this machine: +15.1 s
  p95 per search (budget 1 s).
- **`rewrite`** moved nothing on the primary metric (1 gain, 1 loss) and lost file hits when the
  search is unfiltered.
- **`chunk-overlap`, `chunk-heading`, `chunk-semantic`** lowered the primary metric. For
  `chunk-semantic` (-45 points) most of the drop is the label, not the text: see
  [section 5](#5-reading-each-variant).

Cost: **$0.24 on OpenRouter** of the $9 cap (rewrite calls $0.2347; the rest is query embeddings,
the counter went from 18.832662 to about 19.07). The reranker is local ($0). No Anthropic judge
call was made. Machine time of the stage: about 55 minutes.

## 1. What ran and what did not

| Stage of the plan | Status |
|---|---|
| 2 Re-baseline, retrieval | done: `base` on p1, v2, agent (dev) and H-ret, both modes, 182 searches. **Dev numbers equal the published table exactly** (p1 90/100, v2 60/90/35/70, agent 90/100/40/60 %, filtered) |
| 2 Re-baseline, end to end | **not run**: with no variant passing, nothing needs a paired baseline, and a baseline run alone costs about $1.4 and 31 minutes |
| 3 Retrieval stage | done, order of the plan: `rerank`, `rewrite`, `chunk-overlap`, `chunk-heading`, `chunk-semantic`, one run each on dev + H-ret in the final configuration (no tuning round: the defaults of the harness were the configuration) |
| 4 Gate | applied with `evals/compare_retrieval.py --write`; decisions are in each manifest |
| 5 End to end, RAGAS | not run (no passing variant) |
| combined run of the best two | not run (needs two passing variants) |
| H-agent | not written: it needs the queries of a baseline end-to-end run on H-e2e and hand labels |

Sets: dev 40 questions (p1 10, v2 20, agent 10); **H-ret has 51 questions, not 60** (nine
questions were dropped in the review, see `heldout_review.md` section 8; `distributor` has one
question). Frozen: `h-ret` `5f340d5f8167...` (n=51), `h-e2e` `33449e173c8d...` (n=7, unused here).
`freeze.py check` still passes after the runs.

## 2. Checks that the runs can be trusted

- **Baseline reproduces.** See above; the index hash is `817efb9f...` as in the plan.
- **V1 control** (`--control`: the depth-20 view cut to the node's k equals a plain search): **0 of
  182 searches differ**; 2 only swap chunks whose scores are within noise of each other.
- **The search is not exactly repeatable.** Two identical plain searches returned a different
  order in 1 to 3 of 182 searches, and the scores of one chunk differ by up to about 1.5e-3
  between identical calls (the query-embedding endpoint). Near-tied chunks swap places. This is a
  noise floor for every retrieval figure here: a flip of one question can be noise. It also made
  the first version of the control report a false failure (bug 1 below).
- **Latency was not measured on a verified idle machine.** The manifests say `idle_machine: null`.
  Light read-only commands ran during the `rerank` run (about 15:30 to 15:50: git, grep, a Python
  import check in another worktree). Treat p95 figures as upper-bound-ish, not as a benchmark: the
  pilot measured a rerank p50 of 10.8 s, this run 7.4 s on the same Mac.
- **Hits are label-based.** A chunk carries one parent-section label. See section 5 for what that
  does to chunkers that merge sections.

## 3. Results

**H-ret, 51 questions (held-out, frozen)**

| variant | mode | n | file hit@1 | file hit@3 | section hit@1 | section hit@3 | MRR@20 | node recall | context chars |
|---|---|---|---|---|---|---|---|---|---|
| base | filtered | 51 | 42/51 (82 %) | 50/51 (98 %) | 26/51 (51 %) | 43/51 (84 %) | 0.684 | 45/51 (88 %) | 3919 |
| base | unfiltered | 51 | 37/51 (73 %) | 49/51 (96 %) | 25/51 (49 %) | 39/51 (76 %) | 0.635 | 41/51 (80 %) | 3884 |
| rerank | filtered | 51 | 48/51 (94 %) | 50/51 (98 %) | 39/51 (76 %) | 48/51 (94 %) | 0.859 | 49/51 (96 %) | 4955 |
| rerank | unfiltered | 51 | 43/51 (84 %) | 49/51 (96 %) | 37/51 (73 %) | 44/51 (86 %) | 0.808 | 46/51 (90 %) | 5453 |
| rewrite | filtered | 51 | 44/51 (86 %) | 49/51 (96 %) | 32/51 (63 %) | 43/51 (84 %) | 0.741 | 44/51 (86 %) | 4191 |
| rewrite | unfiltered | 51 | 38/51 (75 %) | 43/51 (84 %) | 27/51 (53 %) | 38/51 (75 %) | 0.656 | 38/51 (75 %) | 4162 |
| chunk-overlap | filtered | 51 | 44/51 (86 %) | 50/51 (98 %) | 28/51 (55 %) | 38/51 (75 %) | 0.667 | 41/51 (80 %) | 1954 |
| chunk-overlap | unfiltered | 51 | 42/51 (82 %) | 47/51 (92 %) | 27/51 (53 %) | 34/51 (67 %) | 0.627 | 37/51 (73 %) | 1970 |
| chunk-heading | filtered | 51 | 44/51 (86 %) | 49/51 (96 %) | 31/51 (61 %) | 41/51 (80 %) | 0.725 | 44/51 (86 %) | 2936 |
| chunk-heading | unfiltered | 51 | 36/51 (71 %) | 45/51 (88 %) | 25/51 (49 %) | 37/51 (73 %) | 0.624 | 41/51 (80 %) | 2844 |
| chunk-semantic | filtered | 51 | 44/51 (86 %) | 50/51 (98 %) | 14/51 (27 %) | 20/51 (39 %) | 0.339 | 22/51 (43 %) | 6926 |
| chunk-semantic | unfiltered | 51 | 40/51 (78 %) | 47/51 (92 %) | 12/51 (24 %) | 18/51 (35 %) | 0.304 | 20/51 (39 %) | 7556 |

**Development sets, p1 + v2 + agent, 40 questions (section columns: the 30 labelled ones)**

| variant | mode | n | file hit@1 | file hit@3 | section hit@1 | section hit@3 | MRR@20 | node recall | context chars |
|---|---|---|---|---|---|---|---|---|---|
| base | filtered | 40 | 30/40 (75 %) | 38/40 (95 %) | 11/30 (37 %) | 20/30 (67 %) | 0.650 | 32/40 (80 %) | 4376 |
| base | unfiltered | 40 | 24/40 (60 %) | 32/40 (80 %) | 8/30 (27 %) | 16/30 (53 %) | 0.549 | 28/40 (70 %) | 3973 |
| rerank | filtered | 40 | 31/40 (78 %) | 38/40 (95 %) | 16/30 (53 %) | 24/30 (80 %) | 0.750 | 34/40 (85 %) | 5331 |
| rerank | unfiltered | 40 | 26/40 (65 %) | 36/40 (90 %) | 13/30 (43 %) | 20/30 (67 %) | 0.673 | 33/40 (82 %) | 5910 |
| rewrite | filtered | 40 | 35/40 (88 %) | 38/40 (95 %) | 14/30 (47 %) | 21/30 (70 %) | 0.716 | 34/40 (85 %) | 4835 |
| rewrite | unfiltered | 40 | 30/40 (75 %) | 37/40 (92 %) | 11/30 (37 %) | 19/30 (63 %) | 0.631 | 31/40 (78 %) | 4689 |
| chunk-overlap | filtered | 40 | 31/40 (78 %) | 35/40 (88 %) | 12/30 (40 %) | 16/30 (53 %) | 0.621 | 28/40 (70 %) | 1908 |
| chunk-overlap | unfiltered | 40 | 26/40 (65 %) | 31/40 (78 %) | 10/30 (33 %) | 13/30 (43 %) | 0.541 | 23/40 (58 %) | 1910 |
| chunk-heading | filtered | 40 | 29/40 (72 %) | 35/40 (88 %) | 12/30 (40 %) | 19/30 (63 %) | 0.656 | 30/40 (75 %) | 2929 |
| chunk-heading | unfiltered | 40 | 22/40 (55 %) | 30/40 (75 %) | 11/30 (37 %) | 16/30 (53 %) | 0.540 | 25/40 (62 %) | 2665 |
| chunk-semantic | filtered | 40 | 26/40 (65 %) | 37/40 (92 %) | 9/30 (30 %) | 16/30 (53 %) | 0.540 | 27/40 (68 %) | 6630 |
| chunk-semantic | unfiltered | 40 | 20/40 (50 %) | 34/40 (85 %) | 7/30 (23 %) | 14/30 (47 %) | 0.474 | 25/40 (62 %) | 7017 |

**H-ret, filtered, by pool size** (pool > 4: the source has more than 4 chunks, so the node's top 4 cut something off)

| variant | pool | n | file hit@3 | section hit@3 | MRR@20 |
|---|---|---|---|---|---|
| base | > 4 | 40 | 39/40 (98 %) | 32/40 (80 %) | 0.634 |
| base | <= 4 | 11 | 11/11 (100 %) | 11/11 (100 %) | 0.864 |
| rerank | > 4 | 40 | 39/40 (98 %) | 37/40 (92 %) | 0.871 |
| rerank | <= 4 | 11 | 11/11 (100 %) | 11/11 (100 %) | 0.818 |
| rewrite | > 4 | 40 | 38/40 (95 %) | 32/40 (80 %) | 0.699 |
| rewrite | <= 4 | 11 | 11/11 (100 %) | 11/11 (100 %) | 0.894 |
| chunk-overlap | > 4 | 40 | 39/40 (98 %) | 27/40 (68 %) | 0.618 |
| chunk-overlap | <= 4 | 11 | 11/11 (100 %) | 11/11 (100 %) | 0.848 |
| chunk-heading | > 4 | 40 | 38/40 (95 %) | 30/40 (75 %) | 0.650 |
| chunk-heading | <= 4 | 11 | 11/11 (100 %) | 11/11 (100 %) | 1.000 |
| chunk-semantic | > 4 | 40 | 39/40 (98 %) | 15/40 (38 %) | 0.308 |
| chunk-semantic | <= 4 | 11 | 11/11 (100 %) | 5/11 (45 %) | 0.455 |

### Cost, time, size

| variant | wall s | search p50/p95 ms | rewrite p50/p95 ms | rerank p50/p95 ms | OpenRouter $ | chunks (median chars) | peak RSS MB |
|---|---|---|---|---|---|---|---|
| base | 78 | 388 / 595 | - | - | 0.0000 | 93 (598) | 202 |
| rerank | 1604 | 536 / 1450 | - | 7370 / 14641 | 0.0000 | 93 (598) | 1108 |
| rewrite | 1287 | 468 / 1019 | 6051 / 10373 | - | 0.2347 | 93 (598) | 209 |
| chunk-overlap | 75 | 377 / 590 | - | - | 0.0000 | 200 (474) | 206 |
| chunk-heading | 75 | 376 / 613 | - | - | 0.0000 | 126 (598) | 202 |
| chunk-semantic | 74 | 376 / 525 | - | - | 0.0000 | 52 (1258) | 194 |

`rerank`: bge-reranker-v2-m3 on Apple MPS in float16 (`max_length` 1024, batch 16, 2,874 pairs, none
over the length, cold start 14.7 s). `rewrite`: `openai/gpt-5-mini`, 182 calls, 0 failures, 25,749
tokens in and 114,120 out (reasoning tokens dominate: about 630 out per call), $0.00129 per call.
The added context for the model: `rerank` +26 % (filtered) and +40 % (unfiltered) characters,
`chunk-overlap` -50 %, `chunk-heading` -25 %, `chunk-semantic` +77 %.

### The questions that changed (primary metric, H-ret, filtered)

- **rerank** (6 gains, 1 losses): gains deezer-2025-songs-count, deezer-label-page-daily-uploads, multi-deezer-which-generators, multi-spotify-disclose-downrank, multi-youtube-label-reach, youtube-own-voice-dub; losses suno-trial-download-monetize
- **rewrite** (1 gains, 1 losses): gains multi-deezer-which-generators; losses youtube-ai-song-focus
- **chunk-overlap** (2 gains, 7 losses): gains deezer-2025-songs-count, multi-deezer-which-generators; losses cid-album-as-one-file, multi-suno-conduct-misattribution, soundcloud-upload-ownership, spotify-approve-releases-protection, spotify-artist-messaging-tone, suno-commercial-verbs, youtube-labelling-since
- **chunk-heading** (1 gains, 3 losses): gains deezer-2025-songs-count; losses deezer-wrongly-flagged, multi-suno-conduct-misattribution, spotify-artist-messaging-tone
- **chunk-semantic** (3 gains, 26 losses): gains multi-spotify-disclose-downrank, multi-youtube-label-reach, youtube-own-voice-dub; losses apple-persona-spec-version, cid-album-as-one-file, cid-royalty-free-library, deezer-ipsos-share, deezer-toggle-when, deezer-wrongly-flagged, distributor-shorts-without-cid, multi-spotify-persona-recommendations, multi-spotify-spam-filter, multi-suno-conduct-misattribution, multi-suno-pro-copyright, soundcloud-monetization-data-owner, soundcloud-tiktok-youtube-removal, soundcloud-upload-ownership, spotify-ai-royalties-same, spotify-partly-ai-role, suno-commercial-verbs, suno-remix-owner, suno-why-limits, udio-my-input-mine, udio-streaming-platforms-named, youtube-label-player-vs-description, youtube-labelling-since, youtube-where-ai-use, ytm-ddex-xml-example, ytm-no-declaration-signals

### Text-level hit (descriptive, not part of the gate)

Does a top-3 chunk *contain* the expected section, not only carry its label? All 81 labelled
questions (30 dev + 51 H-ret), `evals/touched_hits.py` reads `sections_touched` of the chunks.

| variant | mode | n | label hit@3 | text hit@3 | extra hits from merged text |
|---|---|---|---|---|---|
| base | filtered | 81 | 63 (78 %) | 63 (78 %) | 0 |
| base | unfiltered | 81 | 55 (68 %) | 55 (68 %) | 0 |
| rerank | filtered | 81 | 72 (89 %) | 72 (89 %) | 0 |
| rerank | unfiltered | 81 | 64 (79 %) | 64 (79 %) | 0 |
| rewrite | filtered | 81 | 64 (79 %) | 64 (79 %) | 0 |
| rewrite | unfiltered | 81 | 57 (70 %) | 57 (70 %) | 0 |
| chunk-overlap | filtered | 81 | 54 (67 %) | 62 (77 %) | 8 |
| chunk-overlap | unfiltered | 81 | 47 (58 %) | 54 (67 %) | 7 |
| chunk-heading | filtered | 81 | 60 (74 %) | 60 (74 %) | 0 |
| chunk-heading | unfiltered | 81 | 53 (65 %) | 53 (65 %) | 0 |
| chunk-semantic | filtered | 81 | 36 (44 %) | 75 (93 %) | 39 |
| chunk-semantic | unfiltered | 81 | 32 (40 %) | 67 (83 %) | 35 |

## 4. Gate reasons per variant

- `rerank`:
  - primary h-ret file+section hit@3: 84.3 -> 94.1 (+9.8 points; 6 gains, 1 losses, sign test p=0.062)
  - primary fails: needs >= +8 points and p <= 0.05
  - file hit@3 on agent/filtered lost 10.0 points (limit 3)
  - file hit@3 on agent/unfiltered lost 20.0 points (limit 3)
  - added p95 latency per search: +15058 ms (budget 1000 ms): not for the live app
- `rewrite`:
  - primary h-ret file+section hit@3: 84.3 -> 84.3 (+0.0 points; 1 gains, 1 losses, sign test p=0.750)
  - primary fails: needs >= +8 points and p <= 0.05
  - file hit@3 on agent/filtered lost 10.0 points (limit 3)
  - file hit@3 on h-ret/unfiltered lost 11.8 points (limit 3)
  - added p95 latency per search: +10289 ms (budget 1000 ms): not for the live app
- `chunk-overlap`:
  - primary h-ret file+section hit@3: 84.3 -> 74.5 (-9.8 points; 2 gains, 7 losses, sign test p=0.980)
  - primary fails: needs >= +8 points and p <= 0.05
  - file hit@3 on agent/filtered lost 10.0 points (limit 3)
  - file hit@3 on agent/unfiltered lost 10.0 points (limit 3)
  - file hit@3 on h-ret/unfiltered lost 3.9 points (limit 3)
  - file hit@3 on p1/filtered lost 10.0 points (limit 3)
  - file hit@3 on p1/unfiltered lost 10.0 points (limit 3)
  - file hit@3 on v2/filtered lost 5.0 points (limit 3)
  - added p95 latency per search: -5 ms (budget 1000 ms)
- `chunk-heading`:
  - primary h-ret file+section hit@3: 84.3 -> 80.4 (-3.9 points; 1 gains, 3 losses, sign test p=0.938)
  - primary fails: needs >= +8 points and p <= 0.05
  - file hit@3 on h-ret/unfiltered lost 7.8 points (limit 3)
  - file hit@3 on p1/filtered lost 10.0 points (limit 3)
  - file hit@3 on p1/unfiltered lost 20.0 points (limit 3)
  - file hit@3 on v2/filtered lost 10.0 points (limit 3)
  - added p95 latency per search: +18 ms (budget 1000 ms)
- `chunk-semantic`:
  - primary h-ret file+section hit@3: 84.3 -> 39.2 (-45.1 points; 3 gains, 26 losses, sign test p=1.000)
  - primary fails: needs >= +8 points and p <= 0.05
  - file hit@3 on h-ret/unfiltered lost 3.9 points (limit 3)
  - file hit@3 on v2/filtered lost 5.0 points (limit 3)
  - added p95 latency per search: -70 ms (budget 1000 ms)

## 5. Reading each variant

**`rerank`.** On H-ret, filtered: section hit@1 51 -> 76 %, hit@3 84 -> 94 %, MRR 0.68 -> 0.86
(paired bootstrap interval of the MRR change +0.08 to +0.28), node recall 88 -> 96 %. The unfiltered
mode and the dev sets move the same way (dev section hit@3: 67 -> 80 % filtered, 53 -> 67 %
unfiltered). The gain is in the pool > 4 stratum (80 -> 92 %), as the plan expected; the small pools
were already at 100 %. Not part of the test, descriptive only: over the filtered questions of
dev and H-ret together the flips are 11 gains and 2 losses (sign test p = 0.011), but the dev sets
are the ones used for the diagnosis, so this is not a held-out figure. The loss that counts on the
primary metric (`suno-trial-download-monetize`) kept the right file in the top 3 under another
section. The file-level losses are mostly questions where the right file was already at the edge
(`spotify-cover-art-credit`, `agent-cid-ai-music`, `deezer-old-ai-uploads-vanish`, both modes).
Price: a local 568M-parameter model, 1.1 GB peak memory, +7.4 s median and +15 s p95 per search.
Whether the live app could run it was not measured: it is on the Railway Free plan (no GPU;
`deployment.md` says the memory of that plan was not measured), and on this Mac's CPU the same
model needed 43 s at p50 in the pilot.

**`rewrite`.** It helps on the dev set v2 (file hit@3 90 -> 95 % filtered, 60 -> 85 % unfiltered;
section hit@3 70 -> 80 % and 50 -> 65 %) and not on H-ret (84 -> 84 % filtered, 76 -> 75 %
unfiltered; file hit@3 unfiltered 96 -> 84 %). The rewritten queries are long and generic ("ranking
demotion, reduced recommendation exposure, or other enforcement actions ..."); with no source filter
they pull in other platforms' files. Seven of its ten file hit@3 losses (dev and H-ret) are in unfiltered mode. The v2/H-ret
difference may be chance (20 and 51 questions) or a sign that v2 was the set the plan's diagnosis
was built on; this run cannot tell. +6 s median and +10 s p95 per search and $0.0013 per call.

**`chunk-overlap`** (200 chunks, median 474 characters, half the context): lower on every
label-based figure (section hit@3 84 -> 75 %; 2 gains, 7 losses). At the text level it is level
with the baseline (77 % against 78 % of the 81 questions, filtered), at half the context. Its
file hit@3 still fell on the dev sets (p1 100 -> 90 %).

**`chunk-heading`** (126 chunks, same median length as the baseline, no boundary chunks): a small
loss (section hit@3 84 -> 80 %, 1 gain and 3 losses) and a larger one in unfiltered file hit@3
(96 -> 88 %). Inside the noise of the gate, but nothing points to a gain.

**`chunk-semantic`** (52 chunks, median 1,258 characters, largest 6,462; 31 of the 52 cross a
section boundary; only 42 of the 93 sections have a chunk that carries their label). Label-based
section hit@3 fell from 84 to 39 % (3 gains, 26 losses). **This is largely labelling, not
retrieval**: at the text level the top 3 contain the expected section in 93 % of the 81 questions
(filtered) against 78 % for the baseline, 39 of them only because the chunk holds the text under
another label. The plan expected this ("V3 mixes sections ... blurs the section labels"), and it
means the primary metric cannot judge a chunker that merges sections. It is also not evidence in
favour: the context sent to the model is 1.8 times larger, and whether the model answers better,
worse or more expensively with it is an end-to-end question this run did not ask.

## 6. What the gate did, and where it is blunt

- **One flip decided `rerank`.** For the sign test to pass at 0.05, 7 gains against 1 loss (or
  6 against 0) are needed; the result was 6 against 1. The plan's own text gives the same kind of
  example ("7 gains against 1 loss passes, 8 against 2 does not"); the rule was applied as written.
- **The 3-point loss rule is a one-question rule on small sets.** On a 10-question set one lost
  file is 10 points, so `rerank` and `rewrite` fail it on the agent set because of 1 to 2 questions
  while winning on the others. It protects the baseline strictly; it also makes the dev sets of 10
  veto almost anything.
- **The primary metric is label-based**, which is exact for the baseline and for `rerank` (same
  chunks) and unfair to merging chunkers (above).
- **Run-to-run noise** of about 1.5e-3 in scores decides some near-tied orders.

None of this is a reason to change the gate after seeing the numbers; it is a list of what a
second round of the plan should write differently (a minimum on paired flips instead of points on
tiny sets; a text-level metric next to the label for chunkers).

## 7. Recommendation

**Keep the defaults: `RERANK=off`, `REWRITE=off`, `CHUNKING=section`. No setting was changed.**

- Nothing passed the gate, and nothing improved end to end (end to end was not run).
- `rerank` is the one change with positive evidence on held-out questions (+9.8 points, MRR +0.18)
  and it should not be dropped as an idea. It is blocked by cost: on this Mac it adds 7 s per search on
  the GPU (43 s on the CPU in the pilot), and nothing here shows it fits the current deployment. The two ways to make it a
  candidate are a hosted or GPU reranker (latency and cost not measured here) or the smaller
  Jina model measured in the pilot (3.7 s p50 on MPS, weaker on the 10 pilot questions, non-commercial
  license, runs its own code).
- `rewrite`, `chunk-overlap` and `chunk-heading` have no case. `chunk-semantic` has none on this
  evidence, but the text-level figure leaves the question of larger chunks open for an end-to-end
  look.

## 8. Not done, and what it would cost

Budget left under the cap: about $8.76. These are not done because the plan ties them to a passing
gate, not because of money. If the gate is to be bypassed, say so in the notes and call the run
exploratory:

| Option | Cost (estimate from the pilot; not measured at full size) |
|---|---|
| End to end, `base`, dev 3 runs + H-e2e 3 runs (the paired baseline) | about $1.4, about 31 minutes |
| End to end, `rerank` (bge, MPS) on the same cases | about $1.4 and about 2 hours; plus the baseline above |
| RAGAS on 30 samples of one variant (Anthropic judge `claude-haiku-5-5`) | about $0.2 on the judge, about 6 minutes |
| `chunk-semantic` end to end (larger context) | about $1.4 to $1.7, about 31 minutes |

## 9. Bugs found, and tools added (tests written, not run)

1. **`retrieval_eval.py --control` could fail for no reason.** It compared two live searches for
   equal chunk-id lists, but two identical searches already differ in order for near-ties and in
   score by up to 1.5e-3. First run: "1 of 182 differ" with nothing wrong. Now `same_result`
   compares the chunk sets and the scores within 5e-3, and counts swapped near-ties separately
   (`control` returns `(wrong, reordered)`). Tests in `tests/test_retrieval_eval.py` (five, with
   fake pipelines).
2. New, no bug: `evals/experiment_tables.py` (all tables above) and `evals/touched_hits.py` (text-level
   hit), with `tests/test_experiment_tables.py` and `tests/test_touched_hits.py`.

The new and changed tests were called as plain Python, not run with `pytest`; `ruff` was not run
(`CLAUDE.md`). The old held-out test `test_a_held_out_set_that_is_not_written_says_so` skips now
that the set exists.

## 10. Limits

- 51 held-out questions and 40 dev questions, one phrasing each, one expected section per question
  (plus six second-acceptable sections). A question is 2 points on H-ret, 10 on a dev set.
- The held-out set was drafted by a model and edited by the developer (plan rule 2); it is held out
  from tuning, not independent of the corpus.
- 21 snapshots; no test of other platforms or of changes in policy.
- Everything here is retrieval. How a variant changes a verdict, a monetization label or a
  false-permissive answer was not measured.
- Latency: one run each, not on a verified idle machine, one Mac (M1, 8 GB, MPS).
- The embedding endpoint is not repeatable to better than about 1.5e-3 in score.

## Reproduce

```bash
cd backend
uv run python evals/retrieval_eval.py --set p1 v2 agent h-ret --output-dir evals/results/exp/ret-base
uv run python evals/retrieval_eval.py --set p1 v2 agent h-ret --rerank cross --output-dir evals/results/exp/ret-rerank
uv run python evals/retrieval_eval.py --set p1 v2 agent h-ret --rewrite llm \
    --rewrite-cache evals/results/exp/rewrites.json --output-dir evals/results/exp/ret-rewrite
uv run python evals/retrieval_eval.py --set p1 v2 agent h-ret --chunking overlap \
    --output-dir evals/results/exp/ret-chunk-overlap       # also heading, semantic
uv run python evals/compare_retrieval.py evals/results/exp/ret-base evals/results/exp/ret-rerank --write
uv run python evals/experiment_tables.py evals/results/exp --chroma data/chroma
uv run python evals/retrieval_eval.py --set p1 v2 agent h-ret --control
```
