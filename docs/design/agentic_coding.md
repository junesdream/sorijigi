# Agentic coding: how the project was built with Claude Code

How the work with a coding agent is organized, and what checks stand between generated code and
the live service. Everything below can be found in the repository; the history is
`git log` (96 commits, 2026-11-24 to 2026-12-08, counted on 8 December) and
[../decisions.md](../decisions.md).

## Instructions the agent reads

| File | Content |
|---|---|
| `AGENTS.md` (92 lines) | Project goal, folder map, rules, frontend and audio notes, commands. Created in the skeleton commit `8cef044` |
| `CLAUDE.md` | Imports `@AGENTS.md` and adds one rule: "Do not run ruff or pytest; the developer runs them" |

Rules in `AGENTS.md` that steer the generated code: all LLM calls only in `llm.py`; Pydantic
schemas for every input and output; the LLM decides through structured output, code checks and may
only downgrade (for example to `unclear`), never inventing a verdict;
no growing keyword lists or hard-coded decision rules; check LangGraph and LangChain middleware
before writing custom logic; one responsibility per module and a warning above ~300 lines; line
length 100; API types are generated (`npm run gen:api`), never hand-written; read
`frontend/node_modules/next/dist/docs/` before writing Next.js code.

## Planning and decisions

| Item | How |
|---|---|
| Plan | Phases P1 to P9. The plan document is not in the repository; the ids are in commit messages and step titles |
| Unit of work | One step per prompt (the working method of the developer) |
| Record | `docs/decisions.md`: 72 steps, each with What / Why / Alternative / Learned (including limits) |
| Step to plan | P1 Step 8 · P2 Step 9 · P3 Steps 10-11 · P4 Steps 12-18 (P4.1 to P4.5) · P5 Steps 19-23 · P6 Steps 24-29 · P7 Steps 30-34 · P8 Steps 35-45 · P9 Step 46 (P9.1, P9.2, P9.4 in the commits) · Steps 47-72 carry no P-number (a few titles have their own label: B4 in Step 57, R4 in Step 66, R2 in Step 71) |
| Entry format | Fixed by the `decisions-entry` skill (below) |

## Exploration before changes

| Practice | Evidence |
|---|---|
| Read first, change nothing | The review of 2026-12-01 was read-only: `graph/agent.py` and `api/security.py` with their tests and callers (`graph/tools.py`, `graph/checks.py`, `api/main.py`, `config.py`, `api/run_create.py`, `schemas/report.py`, `report-view.tsx`); no test, ruff or eval was run ([../reviews/2026-12-01-core-review.md](../reviews/2026-12-01-core-review.md), "Method") |
| Claims tied to code | Every finding has `file:line`; where it rests on behavior that was not executed, the finding says so |
| Library first | `AGENTS.md` rule; examples in the decisions: LangGraph checkpoints and `RetryPolicy`, LangChain limit, retry and PII middleware (Steps 16, 17, 18) |

## Skills

| Skill (`.claude/skills/`) | Does | Guard |
|---|---|---|
| `decisions-entry` | Finds the next step number, collects facts from the diff and files, appends the four-part entry | Facts only; no secrets; no claim that a check passed that was not run; no commit |
| `eval-regression` | Runs `evals/run_cases.py --runs 3` alone and compares it with the newest `evals/results/regression_*.json` with a pass/fail rule (a mean below the old per-run minimum, or a check that went from 3/3 to 0/3, fails) | `disable-model-invocation: true` (about $0.92 and 21 minutes per run, 18 cases); stops if model, mode or run count differ from the baseline |

Added in commit `6d5d2da` (Step 49); the cost, the 18 cases and the pass/fail rule were added in
Step 72. Used for the regression run of Step 71 (R2, 2026-12-08, baseline `regression_p89.json`,
new file `regression_20261208.json`); the comparison is `backend/evals/compare_regression.py`.
The regression of Step 45 (P8.9) was made by hand before the skill existed.

## Code review

| Item | Detail |
|---|---|
| Review | `docs/reviews/2026-12-01-core-review.md`: 15 findings (none high, 4 medium, 11 low), read-only |
| Disposition | Table in the same file: 6 fixed, 2 known limits, 9 deferred, each with a commit id or a reason |
| Audit | `docs/reviews/2026-12-08-audit.md`: read-only audit against the capstone task (criteria, Case 5 steps, showcase topics, techniques), 10 gaps G1-G10 with a fix each; the fixes of G2, G3, G5, G6 and G9 are in Step 72 |
| Fixes | `ed3135a` (fail-closed access code, request limit on all `/runs` routes, route-guard test), `9b98d32` (bounded error text in report and SSE, clear error for a missing structured answer); logged in Step 50 |

## Verification

| Check | Who and when |
|---|---|
| `uvx ruff check .` and `uv run pytest` (backend), `npm run lint` and `npm run build` (frontend) | The developer, locally, after the agent writes code. The agent does not run ruff or pytest (`CLAUDE.md`); tests that the agent wrote are run by the developer, who reports failures back (for example the route-guard test, Step 50) |
| CI | `.github/workflows/ci.yml` on every push and pull request to `main`: backend `uv sync`, ruff, pytest; frontend `npm ci`, lint, build |
| Tests without an LLM | Fake models and fake checks (for example `tests/api/conftest.py`), so the suite needs no API key |
| Evals with the real model | `evals/run_cases.py` (18 cases, 3 runs), retrieval, judge, injection, baseline and audio evals; overview in `docs/evaluation/iterations.md`; regression checks in Steps 45 and 71, run by hand with the `eval-regression` skill (not in CI: about $0.92 per run) |
| Live checks | Smoke test after a deploy ([deployment.md](deployment.md)). Reported by the developer: a LangSmith trace on 2026-12-01 (Step 48); after the review fixes a live run reached "Done" ($0.016) on 2026-12-01, and on 2026-12-02 a wrong access code was rejected with 401 on Submit and the app showed "Invalid access code" again (Step 50). The 429 of the request limit and the startup refusal without a code are covered by tests only, not checked live |

## Defects found after the code was written

`decisions.md` records each defect and how it was found, not who wrote the faulty line.

| Step | What was wrong | Found by | Result |
|---|---|---|---|
| 11 | A vague verdict definition fixed one case and broke four | The eval, at once | Definitions relative to the described facts; rule: every prompt change gets a full eval run |
| 18 | With async durability a cancel right after a node could lose its checkpoint and repeat paid calls | A test that cancels in the crash window | `durability="sync"`; 7 of 7 resumed, only the interrupted node ran twice |
| 21 | After a resume, a check showed 0 tokens and 0 cost while `cost_complete` was true | A real resume test | Usage of earlier calls recovered from the agent's saved messages |
| 33 | The first Chroma client for a path failed when two threads created it at once; the handled failure left no log | A real browser run, then a reproduction (25 of 25 cold processes failed) | One locked client per process; tracebacks logged |
| 39 | `Distributor` was missing from the checkpoint allowlist | A probe run that logged a blocked deserialization | Added; a test checks that every state type is in the list |
| 43 | The baseline arm's cost was $0.0000 (a hidden recorder); a stray config raised `KeyError: 'configurable'` | Building the eval | Separate context variable; a regression test for the `KeyError` |
| 44 | One click on Approve stamped a report in which a check had failed | Not recorded; described as a gap in the review flow | A reason is required, in the API and the UI |
| 50 | Access check open when `ACCESS_CODE` was empty, raw exception text in the report and the stream, `KeyError` on a missing structured answer | The read-only review | Fixed in `ed3135a` and `9b98d32` |
| 72 | The rule "code only validates" did not match code that sets verdicts to `unclear` or `allowed_with_conditions`; this document and the `eval-regression` skill were out of date | The read-only audit of 2026-12-08 | Wording changed to "may only downgrade"; document and skill updated |

Not shown here: what was not caught. The disposition lists 9 deferred and 2 known-limit items,
and every step names its limits.
