# Retrieval experiment plan (rerank, query rewriting, chunking)

Status: plan only, written 16 December 2026 on `feat/retrieval-experiment`. Nothing in the app,
the evals or the data was changed to write it, and nothing was run that costs money. The few
numbers that are new here were computed offline from files that are already in the repo (marked
"computed for this plan").

**Question:** does a better retriever (a cross-encoder rerank of a wider candidate list, a rewritten
query, or another way to cut the policies into chunks) raise the share of checks that cite the
right policy text and decide correctly, without making the agent more permissive, and at a
runtime and cost that the live app can carry? Each variant changes one thing against the same
baseline.

**Not in scope:** hybrid BM25 + vector search (measured and discarded in P8.2b, see
[retrieval_eval.md](retrieval_eval.md#hybrid-retrieval-p82b)), another embedding model, another
agent model, prompt changes, changing k, and any change to the live app. The result of the
experiment is a measurement and a recommendation; adopting a variant is a separate step.

## 1. The baseline configuration

All of this is as of the current `HEAD`; the experiment starts by checking it again (stage 0).

| Part | Setting | Where |
|---|---|---|
| Corpus | 21 policy snapshots (markdown with front matter), 10 `source` ids | `backend/data/policies/` |
| Chunking | one chunk per `##` section (`MarkdownHeaderTextSplitter`, headers kept in the text) | `rag/ingest.py` |
| Chunk numbers (computed for this plan) | 93 chunks, 93 distinct `file::section`; 125 to 3,276 characters, median 598, p90 1,927; about 20,000 tokens in total (characters / 4) | |
| Index | Chroma collection `policies`, cosine, `openai/text-embedding-3-small` via OpenRouter; rebuilt when the policy files or the embedding model change | `rag/store.py`, `rag/ingest.py` |
| Retrieval | similarity search with `filter={"source": s}` per source; k = 4 for a node with one source, 2 per source for several, merged and sorted by relevance; no threshold, no rerank, no rewrite | `rag/retriever.py` |
| Nodes | `youtube_channel`: `youtube`; `youtube_music_cid`: `youtube_music`, `youtube_cid`, `distributor`; `spotify`, `apple_music`, `deezer`, `soundcloud`: their own source; license: `suno` or `udio` | `graph/nodes/platform.py`, `graph/nodes/license.py` |
| Who writes the query | agent mode (live default): the model writes its queries through the `search_policy` tool, 2.29 per check on average (Iteration 9); fixed mode: two constant queries per check | `graph/tools.py`, `graph/fixed_search.py` |
| Agent | `openai/gpt-5-mini`, OpenRouter, `temperature=0`; limits: 8 model calls, 6 searches, 120 s per attempt | `config.py` |
| Code rules after retrieval | `verify_citations` keeps a citation only if the quote (at least `MIN_QUOTE_WORDS` words) is inside the cited chunk, else the result becomes `unclear`; `reconcile_*` may only downgrade | `graph/checks.py` |

**Pool sizes per source** (chunks that a filtered search can return at all): `apple_music` 4,
`distributor` 4, `udio` 4, `youtube_music` 4, `youtube_cid` 8, `soundcloud` 9, `youtube` 12,
`deezer` 14, `suno` 15, `spotify` 19. Two consequences that shape the plan:

1. With the source filter, "top 20" is the whole source for every source (the largest has 19
   chunks). A rerank of the top 20 is then a full reordering of the platform's text, and the
   candidate list cannot miss the right chunk. The unfiltered mode (93 candidates) is where a
   candidate depth of 20 can still lose the answer.
2. For the four sources with 4 chunks, the k = 4 search already returns everything, so file hit@4
   is 100 % by construction. Aggregate hit@3 on a mixed question set is flattered by these
   sources; hit@1 and section hit@1 are the figures that can move, and results are reported with
   and without them ("pool > 4" stratum).

### Baseline numbers to reproduce

Retrieval (from [retrieval_eval.md](retrieval_eval.md), vector only, source filter on, as a node
searches):

| set | n | file hit@1 | file hit@3 | file+section hit@1 | file+section hit@3 |
|---|---|---|---|---|---|
| P1 (easy) | 10 | 90 % | 100 % | n/a | n/a |
| v2 (hard, creator wording) | 20 | 60 % | 90 % | 35 % | 70 % |
| agent (queries the agents wrote) | 10 | 90 % | 100 % | 40 % | 60 % |

End to end (R2, 8 December 2026, 18 cases, 50 checks per run, 3 runs, `gpt-5-mini`, agent mode;
[iterations.md](iterations.md#regression-check-with-edge-cases-and-abstention-r2)): verdict 90.7 %
(136/150; runs 90.0 / 88.0 / 94.0), monetization 91.3 % (137/150; 92.0 / 90.0 / 92.0), cost
$0.9168 (lower bound, one node without a cost), 1,233.5 s. Scored again for this plan against
today's `backend/evals/cases/*.json`, the stored file `regression_20261208.json` gives exactly the
same two figures, so the labels have not moved since. All 50 labels now carry the status
`confirmed` (R2 was scored with draft and confirmed labels; `--confirmed-only` makes no
difference any more).

Two measures the repo does not report yet, **computed for this plan** from the same file (no model
call):

| Measure (over 3 runs x 50 checks) | R2 value |
|---|---|
| False-permissive verdict (result more permissive than a decided label) | 4 of 141 (2.8 %) |
| False-permissive monetization | 11 of 129 (8.5 %) |
| Severe: label `not_allowed`, result `allowed` (verdict / monetization) | 0 / 0 |
| `conditional` or `allowed` where the label is `unclear` (verdict / monetization) | 0 of 9 / 1 of 21 |
| Cited the labelled `evidence_file` with a verified citation | 124 of 141 checks (87.9 %); 1 check without any citation |

Not recorded anywhere today: latency of a single search, the retrieved chunks of a run (only the
citations that survived), tokens of the R2 run, and any retrieval figure for the checks of an
end-to-end run. The plan adds them (section 5 and 9).

## 2. Test sets

### What exists, and what is not a held-out

| Set | Size | Written | What it has | Honest status |
|---|---|---|---|---|
| P1 `retrieval_cases.json` | 10 | P8.1b | question, sources, expected file | at the ceiling; no section labels; used to discard hybrid |
| v2 `retrieval_cases_v2.json` | 20 | P8.1b | creator wording, expected file + one `##` section, every source at least once | written by the person who read the snapshots; measured twice and used to discard hybrid |
| agent `retrieval_cases_agent.json` | 10 | P8.2a | queries the agents really wrote, sources, expected section | picked from checks with a wrong or unstable verdict: biased towards failures; used for the diagnosis |
| e2e `evals/cases/*.json` | 18 cases, 50 checks | Iterations 1-9, R2 | track input, verdict, monetization label, key action, evidence file | the prompt and rules were tuned on 15 of them over nine iterations; the 3 `edge_*` cases of R2 were added after the tuning stopped, but are labelled by the same person and now part of the regression |

**There is no true held-out set today.** All four are development sets for this experiment: a
variant may be tuned on them (rerank depth, rewrite prompt, chunk size), and any number from them
is a development number. Coverage check, computed for this plan: v2 and agent together label 24 of
the 93 sections; 69 sections have never been a target of a retrieval question.

### Development sets (reused as they are)

- **Retrieval dev:** P1 + v2 + agent = 40 questions, two modes (filtered and unfiltered), exactly as
  `retrieval_eval.py` runs them today, so the baseline reproduces the published table.
- **End-to-end dev:** the 18 cases, 50 checks, 3 runs (the R2 setup).

### New held-out sets (to be written before any variant is run)

| Set | Size | How it is made | What it can show |
|---|---|---|---|
| **H-ret** | 60 questions | each targets one `##` section from the 69 never used; every source id at least 3 times; at least 12 "several platforms say something similar" questions (`multi-` style, like v2); about two thirds in creator wording, the rest in clause-close wording; expected file + one expected section, plus an optional second acceptable section where two are defensible (scored as hit if either matches, reported) | file/section hit@1, hit@3, MRR with a standard error of about 6 points per figure (a question is 1.7 points); a paired difference of about 10 points is visible only when few questions flip |
| **H-agent** | up to 30 queries | the queries the baseline agent issues on the H-e2e cases in one run, all of them, then a random 30 with a fixed seed; labelled by hand afterwards. Replayed as fixed text for every variant | agent-style queries without the selection bias of the existing agent set |
| **H-e2e** | 8 new cases, about 24 checks | at least one case per platform and per license tool, 2 aimed at sections that no label has used; written with labels in the existing schema before any run | a guard, not a test of significance (one check is 4 points); mainly: no variant becomes more permissive than the baseline |

Rules that make H a held-out (they are part of the plan, not a hope):

1. **Write first, freeze, then run.** The files are written and labelled before any variant has been
   built; their SHA-256 goes into a freeze commit and into every run manifest. A change to a
   frozen file after that starts a new set version and burns the old one.
2. **Author.** The developer has seen the v2 miss table and the snapshots, so the best H is
   written, or at least checked, by a second person who has not seen the misses. If that is not
   possible, H-ret questions may be drafted by a model (not the rewrite model) from the section
   text and edited by the developer; the manifest says which way was used. In both cases H is
   held-out from *tuning*, not independent of the corpus.
3. **Tuning only on dev.** Rerank depth, rewrite prompt, chunk sizes and thresholds are fixed on
   the development sets. Each variant runs once on H in its final configuration. The baseline is
   run on H too, but its misses are not used to design a variant.
4. **Labels** for new e2e cases start as `draft` and count for a decision only after they are
   confirmed, as in the existing process.
5. **Limits that stay:** same 21 snapshots (no test of other platforms or of policy changes),
   one phrasing per question, 1 label per check.

## 3. Metrics

### Retrieval (per question, then averaged per set, per mode, per stratum)

- **File hit@1, @3** and **file+section hit@1, @3**: as in `retrieval_metrics.py` (rank of the
  first chunk that matches; hit@k looks at the first k returned chunks). Section labels exist for
  v2, agent, H.
- **MRR** on file and on file+section: the mean of 1 / rank of the first match, over the ranked
  list of **up to 20** chunks (the baseline only ever returns 4, so its MRR is truncated at 4; the
  experiment retrieves 20 for every variant so MRR is comparable, and the node's own k is applied
  afterwards for the node view below). A miss within 20 counts 0.
- **Distinct-section hit@k:** the same, over the first k distinct `file::section` values. Needed
  for the chunking variants, where several chunks of one section can fill the top 3.
- **Node view:** after the variant's pipeline, apply the node's final k (4, or 2 per source) and
  report whether the labelled section is among what the model would see (**node recall**), and
  the number of characters/tokens handed to the model (**context size**).
- **Strata:** filtered (the node's mode; oracle on v2 and H: it uses the expected file's own
  source) and unfiltered (stress test); pool > 4 and pool <= 4; creator wording and
  clause-close wording; same-file-neighbour misses vs. other-file misses (the miss types of
  [retrieval_eval.md](retrieval_eval.md#misses)).

### End to end (per check, 3 runs)

- **Verdict accuracy** and **monetization accuracy**, as `run_cases.py` reports them; mean and
  min-max over the runs.
- **False-permissive rate.** Order: `not_allowed` < `allowed_with_conditions` (monetization:
  `conditional`) < `allowed`. A result is false-permissive when it is higher than a decided label.
  `unclear` is outside the order (an abstention is the safe direction). Rate = false-permissive
  checks / checks with a decided label. Also reported: **severe** (label `not_allowed`, result
  `allowed`), and the permissive answers on `unclear` labels (small n: 9 verdict, 21
  monetization checks per 3 runs). R2 values are in section 1. This is the safety metric: **any
  increase in severe cases is a veto**, whatever the accuracy does.
- **Abstention and false-unclear** as defined in `compare_regression.py` (already reported for R2),
  because a retriever that finds less text makes the model abstain, not err.
- **Evidence-file hit:** at least one verified citation from the labelled `evidence_file` (87.9 %
  in R2). The bridge between retrieval and outcome.
- **Quote-verification downgrades:** findings whose citations were all dropped by
  `verify_citations` (chunk boundaries matter here: a quote that crosses a boundary cannot be
  verified). Counted from the `original_verdict` / unverified note in the stored findings.
- **Stability:** checks whose answer differs between the 3 runs (R2: 14 unstable checks over the 18
  cases, 12 of them on the 15 old cases, verdict and monetization together).
- **Stopped checks** (timeout, search limit), reported, never hidden.

### Operations

- **Latency per search**, split into stages: query embedding, vector search, rewrite call,
  rerank (and the cold start of a model, reported separately). p50 and p95 over at least 100
  searches after one warm-up, measured one at a time on an otherwise idle machine.
- **Wall time per run** (`total_seconds`; concurrency 3 as in every earlier run) and **time per
  check** from the usage records. Differences below about 10 % are not read as a change: R2 and
  P8.9 differ by 10 % on different sets.
- **Cost:** the provider-reported cost per node (OpenRouter), summed, with `nodes_without_cost`
  as a lower-bound note; tokens in and out per node; embedding tokens at the index build; for a
  local model: CPU seconds, peak memory and model download size instead of dollars. The direct
  Anthropic route reports no cost and is **not** used, so all variants stay on `gpt-5-mini`
  through OpenRouter.
- **Memory and size** of anything a variant adds to the live app (reranker weights and RAM).

### Statistics and decision rules (fixed before the first run)

- Paired comparison against the baseline on the same questions or checks. Hit metrics: exact sign
  test on the questions that flip (one-sided, alpha 0.05; for example 7 gains against 1 loss
  passes, 8 against 2 does not). MRR and accuracy: paired bootstrap of the questions or checks,
  10,000 resamples, 95 % interval. No other tests; no "trend" language below these thresholds.
- **Primary metric of the retrieval stage:** file+section hit@3, filtered mode, on H-ret.
  Secondary: file+section hit@1, MRR, node recall, the pool > 4 stratum. Everything else is
  descriptive. One primary metric per stage keeps five variants from producing a "win" by chance.
- **Gate to the end-to-end stage** (a variant is run end to end only if all hold): the primary
  metric gains at least 8 points on H-ret and passes the sign test; no loss above 3 points of file
  hit@3 on any dev or held-out set; the added latency is within budget (p95 below +1 s per search
  for the live app; a variant above that is still measured but marked "not for the live app").
- **Adoption rule (a later step, not part of this plan):** on end-to-end dev and H-e2e together,
  accuracy not more than 2 points below the baseline (the run-to-run range of R2 is 6 points for
  the verdict and 2 for monetization, so smaller differences are noise), **no increase in severe
  false-permissive checks**, no increase of the overall false-permissive rate beyond one check,
  cost and time within +25 %, and the variant must have a gain somewhere: the primary retrieval
  metric or the evidence-file hit.

## 4. Variants

One component changes per variant; everything else (corpus, embedding model, source filter,
final k, prompts, agent model, limits, concurrency) stays as in the baseline. Variant ids:
`base`, `rerank`, `rewrite`, `chunk-overlap`, `chunk-heading`, `chunk-semantic`.

### V1 `rerank`: top-20, then a cross-encoder

- **Change:** the first-stage search returns the top 20 per source (the whole source, see
  section 1) instead of 4; a cross-encoder scores (query, chunk text) pairs; the final list has
  the **same size as the baseline** (4 for one source, 2 per source for several, so the
  anti-crowding rule stays) and goes to the model unchanged. Everything that reaches the prompt
  differs only in which chunks and in what order.
- **Control:** top-20 cut to 4 without a rerank must equal the baseline result exactly (a
  Chroma HNSW search over 93 vectors is effectively exact). If it does not, the harness is wrong
  and nothing else is read.
- **Model candidates:** two sizes, a small English cross-encoder (a MiniLM-class model, about
  22 M parameters) first; a larger one (a `bge-reranker-base`-class model, about 278 M parameters)
  only if the small one shows a gain or if its limits are the reason for no gain. Weights must be
  safetensors at a pinned revision (the same rule as the CLAP model in `audio/constants.py`); no
  pickle weights.
- **Known risk:** both model classes read at most 512 tokens per (query, chunk) pair (to be
  confirmed when the revisions are pinned). Computed for this plan: 7 of the 93 chunks are above
  2,048 characters (about 512 tokens; the longest are `suno_terms::7` with 3,276 and
  `suno_terms::2` with 3,182, about 800 tokens), so they are truncated and the clause that
  answers can be cut off. The run logs how many scored pairs were truncated, and the results
  are also reported without those 7 chunks' questions.
- **Expected effect (a hypothesis, not a result):** the misses in
  [retrieval_eval.md](retrieval_eval.md#misses) are mostly "right file, neighbouring section
  first" and "general AI text beats a specific clause"; a cross-encoder reads question and
  clause together and may fix some of them. It cannot fix a question whose answer is not in the
  candidates (only possible in the unfiltered mode).
- **Where it would live:** the cross-encoder is a model call, so access goes through
  `llm.py` (`AGENTS.md`: the only place that talks to a model). Library first: LangChain's
  `ContextualCompressionRetriever` with a `CrossEncoderReranker` (needs `langchain-community`
  and `sentence-transformers`) before any custom loop; availability in the installed 1.x
  packages (some retrievers moved to `langchain-classic`) is checked in the implementation step.
  New dependencies go into an optional extra (like `audio`), never into the core install or CI.
- **Live-app feasibility** is part of the result: a local cross-encoder adds RAM and a cold start;
  the limitations already say that the audio model does not fit the free Railway plan. The
  decision between "local" and "hosted reranker API" is an open question (section 10); a hosted
  API would be one more outside service that sees the query and the policy text.

### V2 `rewrite`: one rewritten query per search

- **Change:** before the vector search, one LLM call rewrites the query into the wording the
  policies use (platform and tool names kept, no invented facts), then the unchanged k = 4 search
  runs with the rewritten text. One rewrite per search, no multi-query fusion (a multi-query
  variant is a different experiment).
- **Where it can matter:** (a) raw creator questions (v2, H-ret): the plan measures the rewrite
  directly; (b) agent-written queries (agent, H-agent): the model has already written a query, so
  a second model rewriting it may add nothing or hurt (the agent set is keyword lists, which
  P8.2b showed are fragile); (c) fixed mode, whose two queries are constants: a rewrite that
  takes the track into account is a different design and is not tested here.
- **Leak rules:** the rewrite prompt gets the question, the source ids and nothing from the
  labels, the section names or the snapshots; it is frozen on the dev sets and hashed into the
  manifest; the rewrites of every question are stored (they are part of the result and make the
  retrieval stage free to re-score).
- **Model:** a model through `llm.py`, not the agent model by default, to keep the effect of the
  query separate from the effect of a stronger model; `gpt-5-mini` is acceptable if the developer
  prefers one model family (open question). `temperature=0`.
- **Expected effect (hypothesis):** helps creator wording ("my song earns money") reach contract
  wording (the SoundCloud monetization clause); may add drift (a rewrite that adds "AI
  disclosure" pulls in the general AI sections that are already the main distractors).
- **Runs on:** retrieval stage on all sets; in the end-to-end stage the rewrite sits inside the
  `search_policy` tool (agent mode, the live default), so it applies to every search the agent
  makes (about 2.3 per check).

### Chunking variants (V3, V4, V5): the same text, cut differently

All three keep the labels valid: each chunk carries `file`, `chunk_id` (`stem::n`), the parent
`##` heading as `section` (by the largest overlap of the chunk with the section), the list of all
sections it touches, and `start_index`. A chunk that crosses a section boundary is counted and
reported, and scored by its main section only (otherwise a boundary chunk would win twice). Every
variant gets its **own collection** (`policies__<variant>`) with a hash over the policy files, the
embedding model and the chunker settings, so the live collection `policies` is never touched.
`get_chunk_texts` and `get_chunk_metadata` must work for the variant collection (the quote check
and the report read chunks by id).

**The baseline's chunk text has no blank lines:** `MarkdownHeaderTextSplitter` drops them, so a
paragraph split of an indexed chunk finds nothing (checked for this plan: none of the 27 chunks
above 1,000 characters has a paragraph break). Variants that split inside a section therefore
work from the raw markdown.

| Id | Variant | Settings (primary) | Chunks (computed for this plan) | Sensitivity runs (retrieval stage only) |
|---|---|---|---|---|
| V3 `chunk-overlap` | fixed size with overlap over the whole document, headings are plain text | `RecursiveCharacterTextSplitter`, 600 characters (about the median section), 120 overlap | 200 | 300/60 (421 chunks), 1,000/200 (119 chunks) |
| V4 `chunk-heading` | keep `##` sections; split only sections above 1,000 characters at `###` headings and blank lines, greedy to at most 1,000 characters; the section heading is repeated at the top of every part | 1,000-character cap | 131 (26 of the 93 sections are above 1,000 characters) | cap 600 |
| V5 `chunk-semantic` | split where the embedding distance between neighbouring sentences jumps, over the whole document | LangChain `SemanticChunker` (the `langchain-experimental` package, eval-only extra), percentile breakpoint 95, with a minimum chunk size so no 1-sentence chunks | not known until built | percentile 90 and 98 |

- **Library first:** V3 and V4 use `langchain-text-splitters`, which is already a dependency; V5
  uses the existing `SemanticChunker` rather than a custom splitter. No hand-made keyword or
  sentence rules.
- **V3 mixes sections** (the chunk size ignores headings): expected to blur the section labels and
  to raise the share of boundary chunks; that is a result, not a defect of the plan.
- **V4 is the conservative one:** 67 of the 93 sections are untouched, so on most questions it
  equals the baseline; only the 26 long sections change.
- **V5's embedding cost** is the whole corpus embedded sentence by sentence with neighbouring
  context (about three times the corpus tokens); it is small (section 9) but not zero, and the
  breakpoints depend on the embedding model, so they are recomputed whenever it changes.
- **Effects on the model call** are measured, not assumed: context size per search (smaller chunks
  mean less text per call but maybe more searches), `verify_citations` downgrades (a quote that
  spans a boundary), and cost.
- **Hypothesis:** smaller, heading-led chunks help the "contract paragraph that loses to plain
  language" miss and the "neighbouring sections fill the top 3" miss; they can also split a
  clause from its exception and make the verdict less safe. The false-permissive rate is the
  check on that.

### Interactions and a last step

One variant at a time cannot show interactions (a better chunking changes what a reranker sees;
a rewrite changes what any retriever gets). If two variants pass their gates, **one** combined run
(the two best, declared exploratory, same end-to-end protocol) is allowed, and reported as such.

## 5. Procedure and gates

| Stage | What | Output | Stop if |
|---|---|---|---|
| 0 Prerequisites | the harness changes listed in section 8; no behaviour change of the app | merged on this branch | `base` through the new harness differs from the published baseline |
| 1 Write H | H-ret, H-e2e written and labelled; freeze commit with SHA-256 | frozen files | labels disputed: fix before freezing, not after |
| 2 Re-baseline | `base` on dev and H: retrieval (all sets, both modes, top-20 ranked), end to end (dev 3 runs, H-e2e 3 runs); H-agent queries logged from the H-e2e run and labelled | baseline manifest; stored retrieved chunks per check | retrieval dev numbers differ from the published table (then find out why first); R2 figures drift by more than the run-to-run range |
| 3 Retrieval stage | each variant: tune on dev, then once on H; pilot of 10 questions first for latency | per-variant CSV, manifest, table against `base` | the harness control of V1 fails |
| 4 Gate | apply the gate of section 3 | list of variants for stage 5 | none passes: the experiment ends with a negative result, which is written up |
| 5 End-to-end stage | each passing variant: dev 3 runs + H-e2e 3 runs; optional judge and RAGAS sample | per-variant JSON (same format as `--output`), false-permissive table, manifest | a severe false-permissive appears (stop that variant, keep the files); a stage costs more than 1.5 times its estimate |
| 6 Report | `docs/evaluation/retrieval_experiment.md`, one row in the overview of `iterations.md`, one entry in `decisions.md` | write-up with misses per variant | |

Runs are sequential, never two at once on the machine (timings), and the order of variants is
fixed (`rerank`, `rewrite`, `chunk-overlap`, `chunk-heading`, `chunk-semantic`) so a late change
of the environment cannot favour one of them without it showing in the manifest.

## 6. RAGAS: does it fit?

RAGAS (retrieval and generation metrics computed with an LLM judge) is considered, not adopted as
a primary measure. Whether each metric adds something here:

| RAGAS metric | Fit | Why | Decision |
|---|---|---|---|
| Context precision / context relevance | partial | measures how many retrieved chunks are relevant, by an LLM judgment against a reference. Where the gold section is labelled, hit@k and MRR say the same thing exactly, for free, with no judge noise. It adds something where the label is incomplete: the docs name questions with two defensible sections and "one expected section per question" as a limit | optional: judge the top-4 of a 30-question sample of H-ret per variant; report as "judged relevant, labelled or not" next to the exact metrics |
| Context recall | weak | needs a reference answer text; the cases have a one-line `key_action` and a label, not an answer. The check-level `evidence_file` hit is the same idea in a deterministic form | not used |
| Faithfulness | duplicate | the repo already has `evals/judge.py` (grounded decision / reasoning, validated on 10 items by hand: 9 of 10 agree) and the verbatim quote check; a `Finding` is structured output, so it would have to be rendered to text first | optional cross-check only: run it on the 40 findings of `judge_input.json` once, compare with the existing judge; not repeated per variant unless that comparison is good |
| Answer / response relevancy | poor | the answer is a labelled verdict, not free text; the metric would reward length and wording | not used |
| Noise sensitivity | interesting, unusable now | the distractor problem (general AI texts) is the main miss type, but the metric needs reference claims per case | not used; the false-permissive and abstention counts cover the effect |

Practical points if RAGAS is used at all: it must run its LLM and embedding calls through
objects built in `llm.py` (`get_judge_llm()`, `get_embeddings()`), because `AGENTS.md` allows no
other place for model calls; the judge model (`anthropic/claude-sonnet-5.5` through OpenRouter)
rejected forced tool choice in `judge.py` (HTTP 400), and whether RAGAS's own prompts work with it
is to be tested; its API changes between versions, so the version is pinned in an eval-only extra
and is not in the core install or CI; and a judge adds its own noise and cost, so any RAGAS figure
is reported with the sample size and next to the exact metric, never instead of it.
Cost anchor: the existing judge cost $0.353 for 40 findings (about $0.009 each).

## 7. Run manifest

Every run writes a `manifest.json` next to its results, in
`backend/evals/results/experiments/<run_id>/` (`run_id` = `YYYYMMDDTHHMMSS-<variant>-<stage>`),
and the result file stores the manifest's SHA-256. Fields:

| Group | Fields |
|---|---|
| Identity | `run_id`, `started_at` / `finished_at` (UTC), `plan` (path and SHA-256 of this file), `stage`, `variant`, `baseline_run_id` it is compared with, `operator` note |
| Code | git commit SHA, branch, dirty flag (and the diff hash if dirty), `uv.lock` hash, Python version, versions of chromadb, langchain*, langgraph, sentence-transformers / torch / transformers, ragas if used |
| Data | for each dataset: id, path, SHA-256, n, version; the freeze commit of H; label status counts (draft / confirmed); corpus hash (`policies_hash` of the policy files + embedding model) |
| Index | collection name, chunker id and every parameter, chunk count, chunk size distribution (min / median / p90 / max), share of boundary-crossing chunks, tokens embedded, build seconds, embedding model, distance metric |
| Retrieval | mode (`filtered` / `unfiltered` / replay of fixed queries), source filter, candidate depth, final k, `retrieval_mode` (agent / fixed), merge rule |
| Reranker (if used) | model id, revision (commit hash), weights format, max length, device, dtype, batch size, number of truncated pairs |
| Rewrite (if used) | model, provider, temperature, prompt text hash, path of the stored rewrites, number of calls, tokens in / out |
| Agent | model, provider, temperature, prompt hash (`graph/prompts.py`), limits (`max_cost_usd`, `model_call_limit`, `tool_call_limit`, `node_timeout_s`, `max_retries`), concurrency, runs |
| Environment | OS, CPU model, RAM, whether the machine was otherwise idle, network (home / cloud), timestamp of the provider status if relevant |
| Timing | wall seconds; per stage (embed, vector search, rewrite, rerank) p50 / p95 / n; cold-start seconds of any model; per-check seconds |
| Cost | total USD as reported, `nodes_without_cost`, tokens in / out per node and total, embedding tokens, local CPU seconds and peak RSS, judge / RAGAS cost separately |
| Outcome pointers | path and SHA-256 of the CSV / JSON results, retrieved-chunk log (per check: query, rewritten query, chunk ids and scores, in order), number of errors, timeouts, stopped checks |
| Decision | the gate values applied (thresholds from section 3) and their result, written by the script, not by hand |

The retrieved-chunk log per check is new and matters most: today a run stores only the citations
that survived `verify_citations`, so no retrieval figure can be computed afterwards for an
end-to-end run.

## 8. What has to be built before stage 2 (not done here)

Listed so the cost of the plan is visible; none of it is a product change.

1. **Variant indexes:** a collection name (or Chroma directory) per variant, with the chunker
   settings in the hash, selected by a setting or argument for evals only; the live
   `policies` collection and `rag/ingest.py` behaviour stay as they are by default.
2. **A retrieval pipeline the eval can switch:** `search_policy` gets its stages (rewrite,
   candidate depth, rerank, final k) from one config object that defaults to today's behaviour;
   `retrieval_eval.py` gets `--variant`, `--set`, `--mode`, `--output-dir` (today it always
   overwrites the tracked `retrieval_eval.csv` and has no options).
3. **Metrics:** MRR, distinct-section hit@k, node recall and context size in
   `retrieval_metrics.py`; the false-permissive and evidence-file measures next to
   `compare_regression.py` (they read the stored JSON, no model call); stratified reporting.
4. **Retrieved-chunk log** for end-to-end runs, using the existing `SearchRecorder`
   (`--verbose` already records the chunks; it needs to be stored, not printed).
5. **Manifest writer** and the freeze check (the script refuses to run H if the hashes differ).
6. **Optional extras** for the reranker, `langchain-experimental` and RAGAS, none in the core
   install or in CI; revisions pinned in a constants module like `audio/constants.py`.
7. **Tests for the pure parts** (metrics, manifest, chunk-to-section mapping, the control that
   top-20 cut to 4 equals the baseline); the developer runs them.

Status: items 1-7 are implemented, see `retrieval_harness.md` (switches, commands, the places
where it differs from this plan). The held-out sets themselves are still to be written.
The RAGAS judge was fixed afterwards: Claude Haiku (`claude-haiku-5-5`) on the Anthropic API,
the same for every variant, its cost counted apart from OpenRouter.

## 9. Runtime and cost per variant

Estimates, built from numbers that exist in this repo, with the derivation. They are replaced by
measured values after the 10-question pilot of each variant. The pilot has run: the measured
values and the corrected estimates are in `retrieval_pilot.md` (the reranker is far slower than
assumed, the rewrite dearer; the table below is the earlier estimate). All dollar figures are OpenRouter
usage cost for `gpt-5-mini` unless a row says otherwise.

**Anchors**

- Retrieval eval: about 1 minute for about 90 embedding calls (40 questions, 2 modes), so about
  0.7 s per search, serial. Query embeddings are a few dozen tokens each: negligible cost.
- End to end, R2: 54 case runs, 1,233.5 s, $0.9168 for 50 checks x 3 runs, so $0.0061 per check
  and about 8.2 s of wall time per check (concurrency 3, so checks overlap). One check on its own
  takes 25-60 s for one answer (`docs/design/observability.md`).
- H-e2e at about 24 checks x 3 runs is about half of R2: about 590 s and $0.44.
- Embedding price: the OpenAI list price of `text-embedding-3-small` is $0.02 per million tokens
  (to be checked on OpenRouter before the build; the corpus is about 20,000 tokens).
- Judge: $0.353 for 40 findings.

| Stage / variant | Retrieval stage (dev 40 + H-ret 60 + H-agent 30 = 130 questions, 2 modes) | End-to-end stage (dev 3 runs + H-e2e 3 runs) | Estimated cost | Main uncertainty |
|---|---|---|---|---|
| Stage 2 `base` | about 4 min (about 290 searches), under $0.01 | about 31 min, 3 x 18 + 3 x 8 cases | about $1.36 | R2 was a lower bound (one node without cost) |
| `rerank` | about 5-15 min: the baseline 4 min plus 20 pairs scored for each of about 260 searches (a small cross-encoder on CPU is assumed at 0.1-0.3 s per search, a base-size one at 1-2 s; to be measured); first model download about 90 MB (small) or about 1.1 GB (base), sizes from memory, to be confirmed when pinning | about 31 min plus the added latency of a rerank per search (about 2.3 per check, so +0.2-5 s per check) | about $1.36 (no extra model call); local CPU instead | CPU speed of the machine, truncation at 512 tokens |
| `rewrite` | about 8-20 min: 130 rewrite calls serial at 3-8 s (a short call to a reasoning model), plus the search time; stored, so the second mode and any re-scoring cost nothing | +15-45 % wall time: one extra serial LLM call (3-8 s) per search, 2.3 per check, on a 25-60 s check; about 36-45 min | rewrite calls about $0.1 at retrieval level (130 calls at 1/10-1/5 of $0.0061); in the e2e stage about 510 calls ($0.3-0.6) on top: about $1.7-2.0 | whether a reasoning model's hidden tokens make a short call dearer |
| `chunk-overlap` | about 5 min plus index build under 1 min (86,000 characters, about 21,600 tokens, about $0.0005) and 2 sensitivity builds | about 31 min; the model gets about half the text per search at 600 characters: about $1.0-1.7 | about $1.0-1.7 | more searches per check, more quote downgrades |
| `chunk-heading` | about 5 min plus build under 1 min (131 chunks) and 1 sensitivity build | about 31 min | about $1.0-1.7 | |
| `chunk-semantic` | about 6 min plus build 1-3 min (sentence-level embeddings with context, about 60,000 tokens, about $0.001) and 2 sensitivity builds | about 31 min | about $1.0-1.7 | chunk count and size unknown until built |
| Optional: judge on 40 findings | | about 3 min | about $0.35 per variant | |
| Optional: RAGAS sample (context judgment of 30 questions x 4 chunks, faithfulness cross-check once) | | about 5-15 min | about $0.4-1.5 per variant (anchored on the judge's $0.009 per finding; chunk-level judgments are more calls) | version, judge model compatibility |

**Totals**

- Writing H (human time, not machine): about 60 questions with labels and 8 cases with labels;
  estimated at 5-7 hours for one person, more if a second person reviews. Not dollars; it is the
  largest cost of the plan.
- Stage 2, the re-baseline: about $1.36 and about 35 minutes (retrieval 4 min, end to end 31 min).
- Stages 3-4, retrieval stage and gate for five variants: about 1-1.5 hours of machine time and
  about $0.1-0.2 (almost all of it the `rewrite` calls).
- Stage 5 if every variant passes its gate (worst case): the five variants cost $6-9.5 and take
  about 2.5-3.7 hours. If two pass (the likelier outcome on a corpus where the filtered search
  already finds the file 90 % of the time on hard questions): about $2.5-4.
- **Core total:** about $4-6 likely, $7.5-11 worst case. Optional judge and RAGAS for five
  variants: about $4-9 more.
- A hard cap of **$12** for the core and **$25** with the optional measures; a stage that
  reaches 1.5 times its estimate stops and reports.

The numbers for `rerank` latency, `rewrite` call time and the chunk counts of V5 are the least
certain; the first thing the experiment measures is a 10-question pilot of each, and this table
is updated from it before the full run.

## 10. Decisions needed before stage 1

1. **Who writes H-ret and the H-e2e labels** (a second person, a model draft edited by the
   developer, or the developer alone) and whether the second person also confirms the labels.
2. **Reranker hosting:** local weights (RAM and cold start on the live host; a new extra) or a
   hosted rerank API (a new outside service, a query-and-policy-text data flow, a cost per call),
   or "evaluate local only and decide hosting after the result".
3. **Rewrite model:** `gpt-5-mini` (one model family, simpler) or a different small model
   (separates the two effects).
4. **Budget and time cap** (the plan assumes $12 core, $25 with the optional measures, and a
   few days of machine time).
5. **Whether a combined run** (two passing variants) is wanted at all.

## 11. Limits of the plan

- The corpus is small and fixed (93 chunks, 21 files). Gains and losses measured here say little
  about a larger corpus, where candidate depth and rerank matter more.
- The source filter does most of the work in the live app (about 30 points of file hit@3 on v2);
  the node's own filter is an oracle in the retrieval sets, as before.
- Retrieval sets replay fixed queries. In a live end-to-end run the agent writes new queries
  after seeing the first results, so retrieval gains can shrink or grow there; this is why the
  end-to-end stage exists.
- Held-out from tuning is not independent of the corpus or of the people who write the labels;
  one label per question and per check.
- Small numbers: one H-ret question is 1.7 points, one H-e2e check 4 points; the end-to-end stage
  can only exclude large effects and flag safety problems, and it says so.
- Latency and cost depend on the machine, the network and the provider on the day; the manifest
  records them, it cannot remove them.
- Everything is on one agent model (`gpt-5-mini`); the prompts and rules were tuned for it.
