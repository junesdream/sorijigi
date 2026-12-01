---
name: eval-regression
description: Run the full labeled eval (evals/run_cases.py --runs 3) on its own and compare it with the last regression results JSON in a table. Costs about $0.80 and takes about 25 minutes; only when the user asks for it.
disable-model-invocation: true
---

# eval-regression

Re-run the 15-case eval of `backend/evals/cases/` three times and compare it with the previous
run. The numbers come from the files only; do not explain a change without evidence.

## 1. Before starting

- Say what it costs: the last run (`backend/evals/results/regression_p89.json`) took 1370 s and
  $0.80 (`total_cost_usd`, real OpenRouter cost). Wait for the user's go if they did not
  already ask for exactly this run.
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

## 3. Run

From `backend/`, in the background (it runs about 25 minutes; do not poll, wait for the
notification). Name the file with today's date, never overwrite an old results file:

```bash
cd backend && uv run python evals/run_cases.py --runs 3 --output evals/results/regression_YYYYMMDD.json
```

Do not add `--case`, `--model`, `--retrieval` or `--confirmed-only` (that would change what is
compared) and not `--verbose` (it only fills the output). The script prints a summary and
"result written to ...". If it exits without the file, report the error and stop.

## 4. Compare

JSON fields (written by `evals/reporting.py: write_json`): `model`, `retrieval`, `runs`,
`total_seconds`, `total_cost_usd`, `nodes_without_cost`, `per_run[]` (`verdict_accuracy_pct`,
`monetization_accuracy_pct`, `errored_cases`, `verdict_rows[]` / `monetization_rows[]` with
`id`, `check`, `expected`, `actual`, `match`, and `errors`), `findings[]`.

Compute with a small script (write it to the scratchpad, not into the repo; the files are our
own, plain `python3` is fine):

```python
import json, sys
from collections import defaultdict
old, new = (json.load(open(p)) for p in sys.argv[1:3])

def mean(d, k): return sum(r[k] for r in d["per_run"]) / len(d["per_run"])
def runs(d, k): return " / ".join(f"{r[k]:.1f}" for r in d["per_run"])
def matches(d, rows):  # (case, check) -> number of runs that matched
    out = defaultdict(int)
    for r in d["per_run"]:
        for row in r[rows]:
            out[(row["id"], row["check"])] += row["match"] == "yes"
    return out
def unstable(d, rows):
    return {k for k, v in matches(d, rows).items() if 0 < v < len(d["per_run"])}

for k in ("verdict_accuracy_pct", "monetization_accuracy_pct"):
    print(k, f"{mean(old, k):.1f} -> {mean(new, k):.1f}", "| runs", runs(old, k), "->", runs(new, k))
for rows in ("verdict_rows", "monetization_rows"):
    o, n = matches(old, rows), matches(new, rows)
    print(rows, "unstable", len(unstable(old, rows)), "->", len(unstable(new, rows)))
    for key in sorted(set(o) | set(n)):
        if o.get(key) != n.get(key):
            print("  changed", key, f"{o.get(key)}/{old['runs']} -> {n.get(key)}/{new['runs']}")
for name, d in (("old", old), ("new", new)):
    stopped = sum(len(v) for r in d["per_run"] for v in r["errors"].values())
    print(name, "cost", d["total_cost_usd"], "s", d["total_seconds"], "errors", stopped,
          "no-cost nodes", d["nodes_without_cost"], "errored cases",
          sum(r["errored_cases"] for r in d["per_run"]))
```

Run it as `python3 <script> <old.json> <new.json>`.

## 5. Report

One table, old and new side by side, then the list of checks that changed:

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
