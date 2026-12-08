---
name: eval-regression
description: Run the full labeled eval (evals/run_cases.py --runs 3) on its own and compare it with the last regression results JSON, with a pass/fail verdict. Costs about $0.92 and takes about 21 minutes; only when the user asks for it.
disable-model-invocation: true
---

# eval-regression

Re-run the 18-case eval of `backend/evals/cases/` three times and compare it with the previous
run. The numbers come from the files only; do not explain a change without evidence.

## 1. Before starting

- Say what it costs: the last run (`backend/evals/results/regression_20261208.json`) took
  1233.5 s and $0.92 (`total_cost_usd`, real OpenRouter cost; a lower bound, one node reported
  no cost). Wait for the user's go if they did not already ask for exactly this run.
- The eval is the only thing to run. No `pytest` or `ruff` (CLAUDE.md), no second eval at the
  same time (shared rate limit and timing), no other `uv run` meanwhile.
- `backend/.env` needs `OPENROUTER_API_KEY`. The settings `AGENT_MODEL` and `RETRIEVAL_MODE`
  decide model and mode; read them from the new JSON afterwards (`model`, `retrieval`).

## 2. Pick the baseline

The newest `backend/evals/results/regression_*.json` that exists before this run:

```bash
ls -t backend/evals/results/regression_*.json | head -1
```

Not `ablation_*.json` (other models or fixed search), `baseline_eval*.json` (fault test) or the
`injection_` / `judge_` files. Read its `model`, `retrieval`, `runs`, `confirmed_only`; the new
run must have the same values, or the comparison is not like for like (say so and stop).
`evals/compare_regression.py` checks the same four values and stops by itself.

## 3. Run

From `backend/`, in the background (it runs about 21 minutes; do not poll, wait for the
notification). Name the file with today's date, never overwrite an old results file:

```bash
cd backend && uv run python evals/run_cases.py --runs 3 --output evals/results/regression_YYYYMMDD.json
```

Do not add `--case`, `--model`, `--retrieval` or `--confirmed-only` (that would change what is
compared) and not `--verbose` (it only fills the output). The script prints a summary and
"result written to ...". If it exits without the file, report the error and stop.

## 4. Compare

After the eval has finished (not while it runs), from `backend/`:

```bash
uv run python evals/compare_regression.py <old.json> <new.json>
```

It reads the files only (no LLM, no cost). It splits the cases into those in both files (compared)
and those only in the new file (listed row by row, never part of the pass/fail rule), and prints
per metric: accuracy with the per-run values, abstention rate (label `unclear`, result `unclear`),
false-unclear rate, the unstable checks, every changed check (`case / check: old -> new runs
that matched`), and per file the cost, time, stopped checks and `nodes_without_cost`. Check one
number against `verdict_accuracy_pct` in the JSON the first few times; if the script fails,
report its error and do not fall back to guessing.

JSON fields (written by `evals/reporting.py: write_json`): `model`, `retrieval`, `runs`,
`total_seconds`, `total_cost_usd`, `nodes_without_cost`, `per_run[]` (`verdict_accuracy_pct`,
`monetization_accuracy_pct`, `errored_cases`, `verdict_rows[]` / `monetization_rows[]` with
`id`, `check`, `expected`, `actual`, `match`, and `errors`), `findings[]`.

## 5. Pass or fail

Apply this rule to the cases in both files, for verdict and monetization separately, and state
the outcome first:

- **FAIL: a metric is lower than before.** The new mean accuracy is below the lowest per-run
  accuracy of the old file. This is a regression, not noise: find the cause before the change is
  accepted. Look at stopped checks (`errors`) and at checks set to `unclear` by quote
  verification first, because they are not a wrong judgement of the model.
- **FAIL: a check collapsed.** A check that matched in 3 of 3 runs in the old file matches in 0
  of 3 now. Name it, whatever the means are.
- **PASS with a note.** The mean is lower but not below the old minimum, or one check lost one
  run: report it as inside the noise of 3 runs.
- **PASS.** Nothing above.
- Never a failure by itself: new cases, more or fewer stopped checks, cost and time. Report them.

The rule is a decision aid. It is looser than a significance test (3 runs, one model) and it
cannot see a label that changed; if the labels or the cases changed since the old file, say so
before the outcome.

## 6. Report

State PASS or FAIL with the rule that fired, then one table, old and new side by side, then the
list of checks that changed:

| Metric | Old (file) | New (file) |
|---|---|---|
| Verdict accuracy, mean (runs) | | |
| Monetization accuracy, mean (runs) | | |
| Unstable checks (verdict / monetization) | | |
| Checks stopped or errored (`errors`) | | |
| Cost (USD) / time (s) | | |

Under it: each changed check as `case / check: old matches -> new matches`, with `expected` and
`actual` from the rows. Rules for the text:

- Report what the files show. A cause (model noise, a limit stop, a code change since the old
  run) is a hypothesis unless a finding's `error` or `git log` shows it; label it as one.
- Three runs on one model are a small sample: a one-case swing is not a regression. Say so
  when the change is only that.
- Name the old and new file and the date. Do not edit `docs/evaluation/iterations.md` or
  `docs/decisions.md` unless asked (the `decisions-entry` skill can log it).
- Do not commit the new results file.
