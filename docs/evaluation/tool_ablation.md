# Tool ablation: agent with search tool vs fixed search (P8.4)

Question: does the agent need its search tool, or is it enough to run two fixed queries per check
and let the model answer once from the retrieved text? Measured only; nothing was tuned for the
fixed variant. Raw rows (per run, per check) are in
`backend/evals/results/ablation_fixed_search.json`.

## Setup

- **Agent mode (reference):** Iteration 9, `docs/evaluation/iterations.md`. The model writes its
  own queries through the `search_policy` tool (at least two by the prompt, 2.29 on average),
  then answers with a structured `Finding`.
- **Fixed mode:** `RETRIEVAL_MODE=fixed` (`backend/src/music_rights_agent/graph/fixed_search.py`).
  Per check, code runs two constant queries with the source filter and the retriever's default k
  (4 chunks for one source, 2 per source for several): one about the rules and AI labelling, one
  about earning money (the license check has its own pair). The chunks go into the first message,
  the task and track data into the last, and the model answers in one structured-output call
  without a tool. Same model (`openai/gpt-5-mini`), same prompt except the search instructions
  and "as shown by the tool", same limits, retries and PII masking, same code rules
  (`verify_citations`, `reconcile_*`). An invalid `Finding` goes back to the model for a
  correction as in agent mode (the fairness fix; bounded by the model call limit of 8).
- **Run:** `run_cases.py --retrieval fixed --runs 3 --output evals/results/ablation_fixed_search.json`,
  15 cases, 40 checks per run, 120 checks, draft and confirmed labels (as in Iteration 9),
  concurrency 3.

## Results

| Metric | Agent with tool (Iteration 9) | Fixed search |
|---|---|---|
| Verdict accuracy, mean (min-max of 3 runs) | **94 %** (92-95) | 89 % (87.5-90) |
| Monetization accuracy, mean (min-max) | **84 %** (82-88) | 71 % (67.5-77.5) |
| Unstable checks (verdict + monetization) | 14 (4 + 10) | 14 (5 + 9) |
| Checks stopped by a limit (of 120) | not recorded | 1 (timeout, 90 s) |
| `unclear` chosen by the model, not by a stop | not recorded | 3 verdicts, 10 monetization |
| Searches per check | 2.29 | 2 (fixed) |
| Total cost | $0.8774 | $0.5231 (lower bound) |
| Total time | 1503 s | 747 s |
| `youtube_channel` monetization correct (of 15) | 2 | 0 |

Verdict 107 of 120 correct (agent: 113), monetization 85 of 120 (agent: 101). The fixed cost is a
lower bound: 3 nodes reported no cost. Cost is 0.60x and time 0.50x of agent mode. Iteration 9's
numbers are reconstructed from its miss table in `iterations.md` (checks not listed there were
3 of 3), and add up to its published 94 % and 84 %.

## Where the monetization points go

Wrong runs per check (of 3), agent mode (Iteration 9) to fixed mode, only checks that differ.
Net: 19 wrong runs became 35, a loss of 16 runs.

| Check | Label | Wrong runs, agent -> fixed | Fixed mode answered |
|---|---|---|---|
| voice_clone_other_artist / spotify | not_allowed | 0 -> 3 | unclear x3 |
| ai_persona_multi / spotify | allowed | 1 -> 3 | unclear x3 |
| voice_clone_other_artist / license | not_allowed | 1 -> 3 | conditional x2, unclear |
| suno_pro_official_download / apple_music | unclear | 0 -> 2 | allowed x2, unclear |
| fully_ai_deezer / deezer | conditional | 1 -> 2 | allowed x2, conditional |
| human_ai_mastering_only / youtube_music_cid | conditional | 1 -> 2 | allowed x2, conditional |
| no_monetize_youtube_only / youtube_channel | conditional | 2 -> 3 | allowed x3 |
| partly_ai_bassline / youtube_channel | conditional | 2 -> 3 | allowed x3 |
| partly_ai_bassline / apple_music | unclear | 0 -> 1 | allowed, unclear x2 |
| human_ai_mastering_only / spotify | allowed | 0 -> 1 | allowed x2, unclear |
| suno_pro_no_official_download / spotify | allowed | 0 -> 1 | allowed x2, unclear |
| udio_any_platform / spotify | allowed | 0 -> 1 | allowed x2, unclear |
| unknown_other_tool / spotify | allowed | 0 -> 1 | allowed x2, unclear |
| ai_persona_multi / apple_music | unclear | 1 -> 0 | unclear x3 (better) |
| suno_pro_no_official_download / license | not_allowed | 1 -> 0 | not_allowed x3 (better) |

By check type (wrong runs, agent -> fixed): **Spotify 1 -> 10**, Apple Music 1 -> 3, license
2 -> 3, Deezer 1 -> 2, YouTube Music/CID 1 -> 2, `youtube_channel` 13 -> 15, SoundCloud 0 -> 0.

1. **Spotify is the largest loss (9 of the 16 runs), and every one of its 10 wrong runs is
   `unclear`.** The model said the retrieved text does not decide earning, where the labels expect
   `allowed` (5 checks) or `not_allowed`. In agent mode the same checks were nearly always right.
   Hypothesis, not measured here: the constant monetization query does not pull the Spotify chunk
   that settles it, while the agent writes platform-specific queries. The saved result has no
   chunk log.
2. **`youtube_channel` stays at the bottom in both modes** (2 of 15 correct, now 0 of 15; all 15
   answers `allowed`). This is the open YPP label question of Iterations 8 and 9, not a result
   of the tool; fixed mode does not solve it.
3. **The verdict also lost 6 runs** (7 wrong runs became 13): `voice_clone_other_artist` /
   spotify 0 -> 3 (`allowed` x2, `unclear`), `udio_any_platform` / soundcloud 1 -> 3
   (`allowed_with_conditions` x3), `voice_clone_other_artist` / license 1 -> 3, and two Apple
   Music checks 0 -> 1. Three checks gained (`ai_persona_multi` / apple_music, the Suno
   no-download license check, `human_ai_mastering_only` / youtube_music_cid 3 -> 2).
4. **Noise is not the explanation.** Instability is the same (14 in both), and the losses are
   mostly checks with 2 or 3 wrong runs out of 3.

## What the numbers say

Fixed search is half the time and 0.60x the cost, with one model call per check and a fixed
two searches, but it loses 5 points of verdict accuracy and 13 of monetization accuracy against
the agent with a tool. The likely reason is the query itself (not measured): the agent writes
queries for the platform and the tool at hand and searches 2.29 times on average, so it can add
a search when a result is weak, where fixed mode asks the same two generic questions everywhere.
The monetization number is the one that matters for the product, and it is the one that falls.
The tool stays.

## Limit of this comparison

The prompt was tuned for agent mode over Iterations 4 to 9: the rules about conditions and
monetization, the instruction to search once specifically about earning money, and the labels
were all adjusted to what the agent retrieved with its own queries. Fixed mode keeps that prompt
(only the search instruction differs) and its two constant queries were written once and never
tuned, for example by looking at which chunks they return per platform. k is the retriever
default and was not varied. So the result is "this prompt does worse with these two queries",
not "fixed retrieval cannot reach the agent": a per-platform query or a larger k could close
part of the Spotify gap. That would be a tuning loop on 40 labels, and each new constant is one
more rule that grows with every platform, the kind of keyword rule the project avoids.

Also: 15 cases, 3 runs, one model, draft labels included; fixed mode has no `--verbose` log in
the saved result, so the retrieval causes above are hypotheses; Iteration 9 was run earlier and
is reconstructed from its miss table.
