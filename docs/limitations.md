# Known limits and next steps

One line per limit, gathered from the design and evaluation docs and the code review. Each row
links to the place with the detail; nothing here is new. The product output is informational and
not legal advice.

## Security and privacy

| Limit | Source |
|---|---|
| One shared access code: same access for everyone, every run readable, revoked only for all at once | [security.md](design/security.md#known-limits) |
| Per-IP limits can be bypassed with many IPs and are shared behind one NAT; counters are in memory and reset on restart | [security.md](design/security.md#known-limits) |
| The daily budget is approximate (runs count when their stream ends; concurrent starts can overshoot) | [security.md](design/security.md#known-limits) |
| The unmasked track data (including `notes`) stays in checkpoints, the report and the human-review payload | [security.md](design/security.md#known-limits) |
| PII masking covers only email, credit card and IP; phone numbers, names and addresses reach the model; output is not scanned | [security.md](design/security.md#known-limits) |
| LangSmith traces (on in the live service) hold the unmasked track input for 14 days | [security.md](design/security.md#langsmith-traces) |
| The 12-character minimum for `ACCESS_CODE` checks length, not randomness | [Step 50](decisions.md) |
| Prompt-injection eval is small and not adaptive; index poisoning was not tested | [injection_eval.md](evaluation/injection_eval.md) |

## Deployment and operations

| Limit | Source |
|---|---|
| One instance and one volume (SQLite, Chroma), so no scaling; downtime at every deploy | [deployment.md](design/deployment.md#limits) |
| No volume backup, no staging, manual release order | [deployment.md](design/deployment.md#limits) |
| Free-plan resources were not measured; the client IP depends on Railway's proxy header | [deployment.md](design/deployment.md#limits) |
| Rollback steps and the failure table are design, not a record of incidents | [deployment.md](design/deployment.md#limits) |
| Logs have no run id on every line and no central collection; traces exist only for runs made with tracing on | [observability.md](design/observability.md#limits) |
| Audio similarity is off in the live service (the Free plan does not fit it) | [deployment.md](design/deployment.md) |

## Run time

| Limit | Source |
|---|---|
| A check takes 23-90 s (license plus 6 platforms: 377 s in the one trace). The time is the model's structured answer (reasoning tokens), not retrieval or prompt size; the checks run one after another. A rejected answer is repeated (25-60 s) and `NODE_TIMEOUT_S` (120 s) can still be reached; the prompt fix was tried in one run only | [observability.md](design/observability.md#why-a-check-takes-so-long) |

## Policy watcher

| Limit | Source |
|---|---|
| On the live server the Deezer newsroom pages (`newsroom-deezer.com` snapshots) answer HTTP 403, so a check reports them as `error` ("not checked: the server answered HTTP 403") instead of comparing them; the same fetch works locally. Seen by the developer, not investigated (the cause is not known) | [policy_watch.md](design/policy_watch.md#known-limits) |

## Evaluation

| Limit | Source |
|---|---|
| Verdict and monetization numbers: 15 cases, 3 runs, one model; one run cannot separate noise from change | [iterations.md](evaluation/iterations.md#limits-of-the-regression-check) |
| Retrieval sets are small and hand-made; the filtered mode is an oracle; retrieval only | [retrieval_eval.md](evaluation/retrieval_eval.md#limits) |
| Model and tool ablations measure fit to a prompt tuned for gpt-5-mini | [model_ablation.md](evaluation/model_ablation.md), [tool_ablation.md](evaluation/tool_ablation.md) |
| LLM judge checked on N = 10, rubric adapted after the result, labels not independent of an LLM | [judge_eval.md](evaluation/judge_eval.md#limits) |
| Baseline faults are simulated at fixed points; cost is a lower bound; evals must not run in parallel | [baseline_eval.md](evaluation/baseline_eval.md#limits) |
| Audio scores: small correlated set, "same recording, altered" only, style is not identity | [audio_eval.md](evaluation/audio_eval.md#limits) |

## Code review (2026-12-01)

| Limit | Source |
|---|---|
| Usage and cost after a node-level retry is untested (the failed attempt may be missing from the budget) | [core review](reviews/2026-12-01-core-review.md#disposition) |
| Routes hidden from OpenAPI are not covered by the route-guard test | [core review](reviews/2026-12-01-core-review.md#disposition) |
| Deferred: failed codes not logged, code encoding and whitespace, no `WWW-Authenticate`, builtin `TimeoutError` wording, search thread after a timeout, readability points | [core review](reviews/2026-12-01-core-review.md#disposition) |
| Live checks: the 429 of the request limit and the startup refusal are covered by tests only | [Step 50](decisions.md) |

## Next steps (candidates)

All are named in the linked docs as open, deferred or "to consider"; none is planned or scheduled.

| Candidate | Where it comes from |
|---|---|
| Do not store `notes` in checkpoints, hide the input in traces or stop live tracing, add a reviewed phone detector | [security.md](design/security.md#known-limits) ("Mitigations to consider later") |
| Test usage and cost after a node-level retry | [core review](reviews/2026-12-01-core-review.md#disposition) |
| Log failed access codes; strip and fix the encoding of the code; add `WWW-Authenticate` | [core review](reviews/2026-12-01-core-review.md#disposition) |
| A fresh judge sample labeled before looking at the judge; decide whether to constrain reasoning to the cited text | [judge_eval.md](evaluation/judge_eval.md#limits), [Step 41](decisions.md) |
| Adaptive and index-poisoning injection tests, other models and fixed retrieval | [injection_eval.md](evaluation/injection_eval.md#limits) |
| Per-platform queries or a larger k for fixed search; per-model tuning in the ablations | [tool_ablation.md](evaluation/tool_ablation.md), [model_ablation.md](evaluation/model_ablation.md) |
| Volume backup, staging, a check of the client IP behind the proxy | [deployment.md](design/deployment.md#limits) |
| Open YouTube channel questions: retrieval and the YPP labels | [Step 37](decisions.md) |
