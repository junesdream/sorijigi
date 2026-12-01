# Core review, 2026-12-01

**Scope:** `backend/src/music_rights_agent/graph/agent.py` (197 lines) and
`backend/src/music_rights_agent/api/security.py` (30 lines), with the tests that cover them and the
code they call (`graph/tools.py`, `graph/checks.py`, `api/main.py`, `config.py`, `api/run_create.py`,
`schemas/report.py`, `frontend/components/report/report-view.tsx`).

**Method:** read-only. No code was changed, no test, ruff or eval was run (CLAUDE.md). Findings come
from reading; where a finding depends on behavior I did not execute, it says so. Line numbers are
those of the files as read today.

**Result:** no high finding. 4 medium, 11 low. Both files are within the 300-line and 100-column
rules (checked: no line over 100 characters).

| # | Sev. | File:line | Finding |
|---|---|---|---|
| 1 | medium | `api/security.py:26` | Empty `ACCESS_CODE` turns authentication off (fail-open) |
| 2 | medium | `api/security.py:29` | Failed codes are not throttled, so the code can be guessed |
| 3 | medium | `graph/agent.py:189` | Raw exception text goes into the report and the UI |
| 4 | medium | `tests/test_retry.py:176` | Usage and cost after a node-level retry are not tested |
| 5 | low | `api/security.py:29` | Failed codes are not logged |
| 6 | low | `api/security.py:29` | Code comparison depends on encoding and whitespace |
| 7 | low | `api/security.py:30` | 401 has no `WWW-Authenticate` header |
| 8 | low | `tests/api/test_security.py:12` | No test that every route is guarded |
| 9 | low | `graph/agent.py:167` | A missing `structured_response` ends as `KeyError` |
| 10 | low | `graph/agent.py:169` | Any builtin `TimeoutError` is reported as the node timeout |
| 11 | low | `graph/agent.py:160` | A timed-out check leaves its search thread running |
| 12 | low | `graph/agent.py:62` | Limits are read at two different times |
| 13 | low | `graph/agent.py:169` | Four near-identical `except` branches |
| 14 | low | `graph/agent.py:154` | Node name `"license_check"` is a literal here |
| 15 | low | `graph/agent.py:56` | Missing return types on `_middleware`, `_check_agent` |

## Disposition

Status after the fixes of 2026-12-01 (commits `ed3135a`, `9b98d32`). Fixed = changed in code and
covered by a test written for it (the tests were not run by the reviewer; the developer runs them).

| # | Finding | Disposition | Commit or reason |
|---|---|---|---|
| 1 | Empty `ACCESS_CODE` turns authentication off | fixed | `ed3135a`: refuses startup without a code of 12+ characters unless `AUTH_DISABLED=true` |
| 2 | Failed codes are not throttled | fixed | `ed3135a`: per-IP limit on all `/runs` routes, counted before the code check (`RATE_LIMIT_API`) |
| 3 | Raw exception text in the report and the UI | fixed | `9b98d32`: `CheckResult.error` is the type and a fixed text, `max_length=300`; full text only in the log |
| (3) | Raw exception text in the SSE `error` event (follow-up, not a numbered finding) | fixed | `9b98d32`: `error_event` sends the type and a fixed text; full text only in `logger.exception` |
| 4 | Usage and cost after a node-level retry not tested | known limit | Not tested; the failed attempt may be missing from the cost; the daily budget is documented as approximate in `security.md` |
| 5 | Failed codes are not logged | deferred | No user risk; guessing is bounded by the request limit (`ed3135a`), logging would only help detection |
| 6 | Code comparison depends on encoding and whitespace | deferred | No user risk with an ASCII code; a padded or non-ASCII code fails closed (nobody gets in), noted in `security.md` |
| 7 | 401 has no `WWW-Authenticate` header | deferred | No user risk; the frontend does not use the header |
| 8 | No test that every route is guarded | fixed | `ed3135a`: `test_every_runs_route_needs_the_code` and a check that nothing else is open but `/health` |
| (8) | Routes hidden from OpenAPI are not covered by that test | known limit | The test reads `app.openapi()["paths"]`, so a route with `include_in_schema=False` is not seen; the docs paths are not checked either |
| 9 | Missing `structured_response` ends as `KeyError` | fixed | `9b98d32`: `NoStructuredAnswerError`, the check ends `unclear` with a clear message |
| 10 | Builtin `TimeoutError` reported as the node timeout | deferred | No user risk; only the wording of one rare error is wrong |
| 11 | Timed-out check leaves its search thread running | deferred | No user risk; bounded to one query |
| 12 | Limits read at two different times | deferred | Readability; the settings change at runtime only in tests |
| 13 | Four near-identical `except` branches | deferred | Readability |
| 14 | Node name `"license_check"` is a literal | deferred | Readability |
| 15 | Missing return types | deferred | Readability |

## Medium

### 1. Empty `ACCESS_CODE` turns authentication off
`api/security.py:26-27` (and `:17-19`, `config.py:21`)

**Why:** The default is `""`, and `require_access_code` returns without checking when the value is
empty. If the variable is missing in production (a typo, a deleted variable, a new service from the
template), the API is open: anyone can start runs (bounded by the rate limit and the `$2` daily
budget) and read any run by id, including the unmasked `notes`. The only signal is one WARNING line
at startup. `deployment.md` says "never in production", but nothing enforces it.

**Fix:** Fail closed. Either refuse to start with an empty code unless an explicit development flag
is set (for example `AUTH_DISABLED=true`), or add an `ENVIRONMENT=production` setting that makes an
empty code a startup error. Optionally show `auth_enabled` on `/health` so a smoke test after a
deploy sees it. Update `.env.example` and the local quick start (the README says an empty code
switches the check off).

### 2. Failed codes are not throttled
`api/security.py:29-30`, `api/run_create.py:26`, `api/audio.py:117`

**Why:** The slowapi limits sit on `POST /runs` and the audio upload and are evaluated after the
dependency, so a 401 does not count (the tests assert this on purpose). Every other route
(`GET /runs/{id}`, `/stream`, `/review`) has no limit at all. A client can try codes at the speed
of the server. The code is one shared secret that is "available on request", so its strength is
unknown and the length is not checked anywhere.

**Fix:** Count failures per client IP and answer 429 after a few (a second limiter used only inside
`require_access_code`, or a small in-memory counter), and require a minimum length for
`ACCESS_CODE` in `Settings` (for example 24 characters from a generator). Both are cheap; the
IP limit is weak behind NAT or with many IPs (already in `security.md` "Known limits"), so the
length rule matters more.

### 3. Raw exception text goes into the report and the UI
`graph/agent.py:188-189` (also `:178-185`)

**Why:** For any non-limit failure, `error = f"{type(exc).__name__}: {exc}"` is stored in the state
errors and in `CheckResult.error` (no `max_length`, `schemas/report.py:112`), returned by
`GET /runs/{id}` and the review payload, and shown in `report-view.tsx:46-49`. Provider errors
carry upstream details: OpenRouter status and body (credits, rate-limit or moderation messages),
possibly HTML from a gateway, and validation errors can quote input. The SSE `error` event already
cuts to one line of 200 characters (`api/events.py: error_event`); the report does not. This shows
infrastructure details to every holder of the shared code and grows the checkpoint by an
unbounded string. The comment at `:181` says the report keeps "ExceptionType: message", so this is
intended, but the message part is the risk.

**Fix:** Keep the full text in the log (already done by `logger.exception`) and put a bounded
message in the report: type name plus the first line cut to about 200 characters, as `error_event`
does (a shared helper), or a fixed text per class (rate limit, server error, invalid request).
Add `max_length` to `CheckResult.error` so a long string cannot be stored.

### 4. Usage and cost after a node-level retry are not tested
`tests/test_retry.py:176-193`; code at `graph/agent.py:186-187`

**Why:** When a transient error escapes the middleware and the node is retried, `run_check` raises
from inside `record_usage()`, so the recorder of the failed attempt is discarded and nothing from
it reaches `usage` or `total_cost_usd`. Whether paid calls of that attempt are recovered depends on
`include_earlier_calls` and on the inner agent resuming from its own checkpoint (the docstring in
`graph/usage.py` describes it for an interruption). The two node-retry tests only assert
`model.calls`, `findings` and `errors`, and the scripted failures are calls that fail, not calls
that were paid before the failure. I did not run it; it may well be handled, but the budget
(`MAX_COST_USD`, `DAILY_BUDGET_USD`) depends on it and no test says so.

**Fix:** Add a test in the style of `tests/test_resume_usage.py`: script one successful priced call
(a search), then a transient failure that exhausts the call retries, then a success; assert the
node's `tokens_in`, `cost_usd` and `total_cost_usd` include all three paid calls once. If it fails,
the fix belongs in `run_check` (collect the failed attempt's usage before re-raising) rather than
in the test.

## Low

### 5. Failed codes are not logged
`api/security.py:29-30`
**Why:** A wrong or missing code raises 401 silently. Nobody can see a guessing run in the Railway
log, and finding 2 cannot be checked after the fact.
**Fix:** `logger.warning("Rejected access code from %s", request.client.host)` (never log the code
itself), at most once per IP per minute if the volume is a concern.

### 6. Code comparison depends on encoding and whitespace
`api/security.py:28-29`, `config.py:21`
**Why:** Starlette decodes header values as latin-1; the code then encodes the received text as
UTF-8 and the expected value as UTF-8. A browser sends a character up to U+00FF as one latin-1 byte
and matches; `curl` or another client that sends the UTF-8 bytes does not match the same code. The
test `test_non_ascii_code_is_401_not_a_crash` only covers a wrong code, not a correct non-ASCII
one. Separately, `Settings` does not strip `access_code`, so a trailing space or newline pasted
into a host variable makes every login fail (clients strip header values).
**Fix:** Strip the value in `Settings` and require ASCII (`str.isascii()` in a validator, with a
clear startup error), then the comparison needs no encoding rules. Add one test with a correct
non-ASCII code or the validator's error.

### 7. 401 has no `WWW-Authenticate` header
`api/security.py:30`
**Why:** RFC 9110 says a 401 response must carry the header. The standard `APIKeyHeader` with
`auto_error=True` would add it; the custom exception does not. Clients and proxies that act on it
get nothing. The frontend does not depend on it.
**Fix:** `HTTPException(..., headers={"WWW-Authenticate": "APIKey"})`.

### 8. No test that every route is guarded
`tests/api/test_security.py:12-17`, `api/main.py:56-58`
**Why:** Authentication is applied per `include_router(..., dependencies=guarded)`. The test checks
four routes and the audio test checks one more. A new router added without `guarded`, or a route
added on `app` directly, would be open and no test fails (the structure is fail-open, see 1).
**Fix:** One test that walks `app.routes`, skips the public set (`/health`, `/docs`,
`/openapi.json`, `/redoc`, `/docs/oauth2-redirect`), and asserts a request without the code
returns 401 for every other path and method.

### 9. A missing `structured_response` ends as `KeyError`
`graph/agent.py:167`
**Why:** `result["structured_response"]` raises `KeyError` if the agent ends without a structured
answer (for example when the model replies with plain text and no tool call; I did not reproduce
this with the real provider). It is caught by `except Exception`, not retried, and the report shows
`KeyError: 'structured_response'`, which tells the reader nothing.
**Fix:** `response = result.get("structured_response")`; if it is `None`, set a note such as
"The model returned no structured answer." and take the same `unclear` path. Add a test next to
`tests/test_limits.py:106`.

### 10. Any builtin `TimeoutError` is reported as the node timeout
`graph/agent.py:169-171`
**Why:** `asyncio.wait_for` raises `TimeoutError`, but so can code inside (a socket or library
raising the builtin). The message then says "timed out after 90 s" for a failure that was not the
node limit, and `is_transient` (which lists `ConnectionError`, not `TimeoutError`) does not retry
it.
**Fix:** Distinguish the two: wrap the limit with `asyncio.timeout()` and check
`cm.expired()`, or catch `TimeoutError` only around the `wait_for` call and let other
`TimeoutError`s fall through to the generic branch.

### 11. A timed-out check leaves its search thread running
`graph/agent.py:160-162`, `graph/tools.py:30`
**Why:** `search_policy` is a sync tool, so it runs in an executor thread; cancelling the task on
timeout cannot stop the thread. The embedding call and the Chroma query finish in the background
and the next node already runs. The effect is bounded (one query) but it holds the Chroma client
and an OpenRouter request, and its result is dropped.
**Fix:** Make the tool async (`ainvoke` on the embeddings and an async store call) or accept and
document it. At least add a note at `agent.py:160`.

### 12. Limits are read at two different times
`graph/agent.py:62-69`, `:90-113`, `:170-176`
**Why:** `_middleware` reads the settings once when `_check_agent` or `_fixed_agent` is first
built (`lru_cache`), while the error texts read `settings.model_call_limit` and
`tool_call_limit` at call time. With a settings change after the first check (tests do this, which
is why they call `cache_clear()`), the message can name a limit that was not applied.
**Fix:** Keep the limits next to the agent (return them with the cached agent) or build the message
from the exception (`ModelCallLimitExceededError` carries the counts and limits in recent
LangChain versions; check the installed one).

### 13. Four near-identical `except` branches
`graph/agent.py:169-177`
**Why:** Timeout, model limit and tool limit repeat the same three lines (build text, assign two
names, log a warning). `run_check` is 45 lines with five handlers, which makes the control flow
(especially the re-raise at `:186-187`) harder to see.
**Fix:** A small mapping or helper `_stopped(check, text) -> tuple[str, str]` that also logs, and
move the generic branch's retry decision into a function (`_should_retry(exc)`), which also gives
it a direct unit test.

### 14. Node name `"license_check"` is a literal here
`graph/agent.py:154`
**Why:** The node name for the usage record is derived by `check == "license"`, while the graph
builder registers `"license_check"` separately. If the node is renamed, the usage rows stop
matching the nodes (the UI timeline and `NodeUsage.node` use that name).
**Fix:** Pass the node name from the node (`license_check`, `make_platform_node`) into `run_check`,
or define the constant once next to `TOOLS_WITH_TERMS`.

### 15. Missing return types
`graph/agent.py:56`, `:91`, `:103`
**Why:** `_middleware(...) -> list` and the two cached factories have no useful return type, so
editors and type checkers cannot see the agent's interface (`ainvoke`). Not a bug.
**Fix:** `-> list[AgentMiddleware]` and `-> CompiledStateGraph`.

## Test gaps (not covered above)

| Gap | Where it would go |
|---|---|
| Node-level retry usage and cost (finding 4) | `tests/test_retry.py` |
| Agent result without `structured_response` (finding 9) | `tests/test_limits.py` |
| Builtin `TimeoutError` raised inside the agent (finding 10) | `tests/test_limits.py` |
| Long exception text in the report is bounded (finding 3) | `tests/test_limits.py` |
| Every route needs the code (finding 8) | `tests/api/test_security.py` |
| Correct non-ASCII or whitespace-padded code (finding 6) | `tests/api/test_security.py` |
| Production start with empty `ACCESS_CODE` is refused (finding 1) | `tests/api/test_security.py` |

## Checked, no finding

- `secrets.compare_digest` is used on bytes, so non-ASCII input does not raise (tested), and
  missing and wrong codes give the same 401 body.
- `except Exception` in `run_check` does not catch `CancelledError`, so a client disconnect still
  cancels the node (Step 21).
- The PII middleware sits before the retry middleware, and the tests check that redacted input is
  what the model sees and that tool results stay verbatim (`tests/test_retry.py:218-250`).
- The limit, timeout and failure paths all return an `unclear` finding with an error, so the graph
  does not crash; the existing tests cover each of them.
- `/health`, `/docs` and `/openapi.json` being public is documented in `security.md` and in the
  code comment; not a finding.
- No secret or access code is logged or put into an exception message.
