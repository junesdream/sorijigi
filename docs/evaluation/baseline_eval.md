# Harness against a simple loop (P8.7)

Question: what do the checkpoints, the resume and the retries of the graph ("harness") buy over the
simplest thing that runs the same checks (a loop)? Measured under the same simulated faults. Script:
`backend/evals/baseline_eval.py`; rows in `backend/evals/results/baseline_eval_crash.json`
(`--faults crash`) and `backend/evals/results/baseline_eval.json` (`--faults crash+tool`).

## Setup

- **Cases:** the 7 eval cases with at least 3 checks (the same filter as `resume_eval.py`), one run
  each, `openai/gpt-5-mini` with the default settings (the model is not recorded in the JSON).
- **Harness arm:** the real graph with SQLite checkpoints (durability `sync`), the node retry
  policy and the call retries of the agent. After the crash the run is resumed in a new connection
  and a new graph (`resume_eval.check_case`): only the interrupted node runs again.
- **Simple arm:** the same check functions one after the other, no checkpointer. After the crash
  it starts again from the first check.
- **Faults, identical for both arms** (`--faults`):
  - `crash`: the run is cancelled 3 s after the 3rd check started (checks 1 and 2 are finished).
    This isolates the **checkpoint effect** (cost, repeated checks, time). The simple loop keeps its
    call retries here, so the arms differ only in checkpoint and resume.
  - `crash+tool` (default): the crash plus one transient tool error (a connection error on the first
    search) in the 3rd check's run after the crash, i.e. in the resumed node or the restarted loop.
    The simple loop has no call retry in this mode, so the **retry effect** shows too.
- **Metrics:** completion (every expected check has a finding and none was stopped or failed),
  cost as reported by OpenRouter, repeated checks (check runs beyond the first), time. Cost and time
  are totals over the 7 cases.

## Results

`--faults crash` (checkpoint effect only):

| | Harness | Simple loop |
|---|---|---|
| Completion | 7 / 7 | 7 / 7 |
| Cost | $0.1564 | $0.2480 (1.59x) |
| Repeated checks | 7 | 20 |
| Time | 761 s | 1207 s (1.59x) |

`--faults crash+tool` (checkpoint and retry effect):

| | Harness | Simple loop |
|---|---|---|
| Completion | 7 / 7 | **0 / 7** |
| Cost | $0.1529 | $0.1933 (1.26x) |
| Repeated checks | 7 | 20 |
| Time | 739 s | 981 s (1.33x) |

1. **The checkpoint saves a third of the cost and the time under a crash.** Both arms complete
   every case, but the simple loop repeats the finished checks as well: 20 check runs against 7
   (the harness repeats only the interrupted node, once per case, as in `docs/evaluation/resume.md`).
   The harness spends 37 % less ($0.092 less over the 7 cases) and needs 37 % less time. The
   simple arm repeats 3 check runs per case (the two finished checks and the interrupted one),
   in `human_ai_mastering_only` 2: its license check (tool `other`) makes no model call, so it is no
   check run.
2. **One transient tool error ends every simple run incomplete.** Without a retry the 3rd check
   (spotify, apple_music or soundcloud, depending on the case) fails and the run has a placeholder
   `unclear` finding for it: 0 of 7 complete. The harness retries the call and completes 7 of 7.
3. **The simple arm looks cheaper in `crash+tool` ($0.193 against $0.248 in `crash`), probably
   because the failed check stops early and its result is missing** (the per-call cost of the
   failed check was not looked at). That is not a saving: the run is incomplete. Compare cost only
   between arms with the same completion.

## Limits

- **Cost is a lower bound.** A model call that the crash cuts in flight reports no cost and is
  missing in both arms (`resume.md` has the same limit for the harness). The simple arm sees
  every completed call of both passes through a callback; the harness takes the cost of the
  saved nodes from the state plus the completed calls of the aborted node.
- **The faults are simulated.** The crash is a cancel of the task 3 s after the 3rd check started,
  at one fixed point, not a killed process or a lost machine. The tool error is one injected
  connection error at one fixed place. Real outages are longer, come at other times and hit
  several calls.
- **The completion difference of `crash+tool` is mostly by design.** The plan puts the error in a
  place where the simple loop has no retry, so 0 of 7 follows from the fault plan; what is measured
  is how a failed check ends (a placeholder, the run incomplete), not how often it would
  happen. The cost, repeat and time numbers of `crash` are the measured effect of the checkpoint.
- **Small N:** 7 cases, one run each, one model, no repeat for variance. Time depends on the
  provider that day. The 1.59x is consistent across the 7 cases (1.25x to 1.96x in cost per case)
  but the sample is small.
- **The simple loop is the simplest loop.** A loop with a result cache, a retry around every call,
  or its own checkpoint file would sit between the two arms; none was built.
- **Do not start evals in parallel.** The script patches module attributes (`run_check`,
  `search_policy`) and the `max_retries` setting for its run, and deletes and reuses
  `data/baseline_eval.db`. A second eval or this one twice at the same time would mix faults,
  settings and checkpoints.
