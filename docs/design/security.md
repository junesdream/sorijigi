# Security and privacy notes

## PII masking (model input)

The check agents (`graph/agent.py`) use LangChain's `PIIMiddleware` with the built-in detectors
`email`, `credit_card` and `ip`, strategy `redact` (`[REDACTED_EMAIL]`, ...). It is applied to the
model input only: the user message that contains the track data. Tool results (policy text, URLs,
quotes) are not touched, so citations stay verbatim. There are no custom word lists or regexes.

## API access and abuse limits

- **Accounts and login.** Every route of user data needs a signed-in user: `/runs`, `/catalogs`
  and `/policy-checks`. Accounts are email and password (`fastapi-users`, passwords hashed with
  argon2id only, 10 to 128 characters, email lowercased and unique case-insensitively), stored in
  the `users` table of `data/app.db`. `POST /auth/login` (the OAuth2 password form) sets the
  session as a JWT (HS256, signed with `AUTH_SECRET`, valid `AUTH_SESSION_HOURS`, default 168) in
  an **httpOnly** cookie named `session`, so no script of the page can read it; `POST
  /auth/logout` clears it; `GET /auth/me` says who is signed in. A missing, expired or invalid
  session gives 401 `not signed in`. `/health` and the docs (`/docs`, `/openapi.json`) are public.
  `is_active` is read from the database on every request, so switching an account off works at
  once.
- **Sign-up is open: email and password.** `POST /auth/register` takes an email and a password
  and nothing else (an `invite_code` an old page still sends is ignored); there is no invite code
  any more and no `ACCESS_CODE`. What holds the cost instead, every layer enforced by the API:
  1. the per-IP sign-up limit (`RATE_LIMIT_REGISTER`, default `5/hour`; every attempt counts),
     so making many accounts is slow;
  2. the per-user limits and budget (`RATE_LIMIT_RUNS` and the others below,
     `USER_DAILY_BUDGET_USD` default 0.5), so one account cannot spend much;
  3. the **service** budget (`DAILY_BUDGET_USD`, default 2.0) over all accounts together, so
     even many accounts cannot spend more than that in a day (UTC), plus `MAX_COST_USD` per run.
  The service budget is the hard cap; the per-user share only keeps one person from using up the
  day for everybody. A taken address is 400 `REGISTER_USER_ALREADY_EXISTS`, so anyone can learn
  whether an address is registered, at the rate of the sign-up limit (see Known limits). Login
  errors are one answer for an unknown address and a wrong password (400 `LOGIN_BAD_CREDENTIALS`).
  With `AUTH_DISABLED` (no login) the sign-up answers 403 `SIGNUP_DISABLED`.
- **Fail closed.** At startup the service refuses to run (`RuntimeError`, the secret is never
  logged) if `AUTH_SECRET` is empty or shorter than 32 characters. The only way to run without a
  login is `AUTH_DISABLED=true` with an empty `AUTH_SECRET` (local development and tests; a
  warning is logged): every request is then the demo owner. A secret that is set always keeps the
  login on, even with `AUTH_DISABLED=true` (a warning says the flag is ignored), so a flag left
  behind cannot switch off the login. An `ACCESS_CODE` left on a host is ignored. `SameSite=None`
  without `Secure` is refused at startup too (browsers would drop the cookie).
- **Private histories.** `runs` and `catalogs` have an `owner_id`. `GET /runs` lists only the
  runs of the person who asks; a run, its stream, review, audio, upload pack and a catalog of
  somebody else answer **404**, the same as an unknown id, so ids cannot be probed. Audio results
  of the similarity and light modes are columns of the run, so they follow the run's owner; the
  audio check jobs (`AUDIO_MODE=check`) are rows of their own (`audio_jobs`, by `run_id`) and both
  job routes check the run's owner first (a job of somebody else answers 404 `unknown run`). Policy checks are shared (the policy watcher has one result for
  the service): any signed-in user reads and reviews them, but `runs_marked` only lists the
  viewer's own runs. Runs that existed before the login belong to a **demo owner** (a row
  `demo@demo.invalid`, inactive, with a random discarded password, so nobody can log in as it).
  The operator moves them to a real account with `python -m music_rights_agent.auth.admin
  claim-demo EMAIL`; `set-password EMAIL` resets a forgotten password (there is no email, so no
  self-service reset).
- **Cross-site cookie and CSRF.** The cookie is `SameSite=Lax` and not `Secure` by default (local
  development). The live deployment is cross-site (Vercel and Railway have different registrable
  domains), so production sets `AUTH_COOKIE_SAMESITE=none` and `AUTH_COOKIE_SECURE=true`, and the
  frontend sends `credentials: "include"`; CORS names the exact origins in `CORS_ORIGINS` (never
  `*`) and allows credentials. Because `SameSite=None` sends the cookie on cross-site requests, an
  origin check guards every unsafe method (POST, PUT, PATCH, DELETE): a request that carries an
  `Origin` header which is not in `CORS_ORIGINS` is 403 `untrusted origin`. A request without
  `Origin` (curl, scripts) is not a browser cross-site request and is allowed; it still needs the
  session.
- **Request limit on all routes of user data.** Every request counts against one per-IP counter
  (`RATE_LIMIT_API`, default `30/minute`, slowapi's limiter storage) **before** the login is
  checked, so anonymous guessing is slowed too. Over the limit gives 429 with `Retry-After`. The
  limit does not apply to `/health` and the docs. Login and sign-up have their own per-IP limits
  (`RATE_LIMIT_LOGIN`, default `10/minute`; `RATE_LIMIT_REGISTER`, default `5/hour`); wrong
  passwords and sign-ups with a taken address count, so guessing either is slowed to those rates.
- **Run and upload limits (per user).** `POST /runs` is limited per signed-in user with slowapi
  (`RATE_LIMIT_RUNS`, default `5/hour`, in-memory counters, reset on restart); the audio upload,
  catalogs and policy checks have their own (`RATE_LIMIT_AUDIO`, `RATE_LIMIT_CATALOGS`,
  `RATE_LIMIT_POLICY_CHECKS`). The limit key is the user, not the IP (the IP is the fallback for
  an anonymous request), so one person behind a shared address does not use up the others'
  runs. Over the limit gives 429. Requests rejected earlier (401, 422) do not count here (they do
  count for the per-IP request limit above). Behind a reverse proxy uvicorn must run with
  `--proxy-headers` (and a trusted `--forwarded-allow-ips`), otherwise every client has the
  proxy's IP. The Docker image of the backend starts uvicorn with `--proxy-headers` and
  `--forwarded-allow-ips` from `FORWARDED_ALLOW_IPS` (default `*`, which is only safe where
  nothing but the proxy can reach the port, as on Railway). Setup and a check after the deploy:
  [deployment.md](deployment.md).
- **Daily budgets.** The cost of every run is stored in the `runs` table whenever its stream ends
  (paused, done, error or cut by a disconnect). `POST /runs` sums the cost of the runs created
  today (UTC) and answers 429 once **the user's** runs reach `USER_DAILY_BUDGET_USD` (default
  0.5; the cost of the upload pack counts) or **all** runs reach `DAILY_BUDGET_USD` (default
  2.0); no graph is started. So one account cannot use up the service's budget for the others.
  The first stream of a created run (`GET /runs/{id}/stream`) makes the same checks. The stored
  cost of a run is its graph cost plus its upload pack, also when a stream is reopened later.
  This is on top of the per-run limit `MAX_COST_USD`. `POST /catalogs` makes the same checks and
  has its own limit because one upload creates up to 20 runs. A catalog also has a total budget
  (`CATALOG_BUDGET_USD`, default 1.0): its tracks that have not started are refused with 429
  once the catalog's runs reach it ([catalog.md](catalog.md)).
- **Policy watcher.** `POST /policy-checks`, `GET /policy-checks/latest`, `GET /policy-checks/{id}`
  and `POST /policy-checks/{id}/review` need a signed-in user and the request limit; the POST has
  its own per-user limit (`RATE_LIMIT_POLICY_CHECKS`, default `2/hour`), one check at a time
  (409), and its model cost counts into the service budget (`DAILY_BUDGET_USD`) but into nobody's
  own budget (a policy check has no owner). The POST answers 202 and the check runs in a
  background task; the reviews are serialized by a lock and only mark runs (`run_rechecks`):
  they never edit a snapshot, a report or the index. It is the only code that fetches URLs: the
  URLs come from the snapshots' front matter, never from a request, and every hop (redirects
  included) must be https on a host that occurs in a snapshot URL, so it cannot be steered to
  other hosts or internal addresses. Size and time are capped; the page text goes to the model as
  untrusted data ([policy_watch.md](policy_watch.md)).
- **Input limits.** Free text is capped (title and artist 200, other tool name 100, notes 1000,
  review comment 2000, override note 1000 characters); lists are capped at the size of their enum.
  Longer input gives 422.
- **Documented errors.** Every route lists its 401/403/404/409/422/429 responses in `/docs`;
  error bodies are `{"detail": "..."}`.
- **Frontend.** The session cookie belongs to the API's origin and the page cannot read it. The
  page asks `GET /auth/me` who is signed in; a signed-out visitor of a page of user data is sent
  to the login (`?next=` the page), and a 401 from any call ends the session in the page and sends
  to the login with `expired=1`, which says the session ended. The header's top bar shows "Log
  in" and "Sign up", or the signed-in address with a menu that logs out. Logging out, or another person
  logging in on the same tab, clears the form drafts of the tab (`sessionStorage`), so the next
  person does not find them. The `?next=` of the login is only followed if it is a path of the
  app (no `//host`, no `https://…`).
- **Tests.** `tests/api/test_security.py` walks the app's routes: every route of user data must
  answer 401 without a session, and nothing outside it may be open except `/health`, the docs
  paths and the `/auth` routes, so a new unguarded route fails the test. `test_auth.py` covers
  the open sign-up (and that its accounts stay inside the per-user and service budgets), login,
  logout, cookie flags, the origin check and the limits;
  `test_owners.py` has a case for every route that takes a run or catalog id (another user gets
  404); `test_user_budget.py` and `test_legacy_owner.py` cover the per-user budget and the demo
  owner. In the browser, `frontend/e2e/auth.spec.ts` covers the login and sign-up pages, the
  redirect of the gate and the account menu in English, German and Korean.

## Audio similarity (references and model)

- **Model supply chain.** The CLAP weights (`laion/clap-htsat-unfused`) are a pickle
  (`pytorch_model.bin`, no safetensors): loading a pickle can run code. So the model is only ever
  loaded from the LAION repository at the **pinned revision** in `audio/constants.py`
  (`MODEL_REVISION`); `from_pretrained` always gets `revision=`. Changing the revision is a
  reviewed code change that also needs rebuilt reference embeddings (the manifest records the
  revision and a test fails on a mismatch). Never load weights from user input, another repo or
  `main`. The feature is off by default (`AUDIO_MODE=off`; the weights are only used in `full`) and
  `torch` is only imported when the first embedding is made.
- **SONICS weights (stage F)** are a pickle too (`pytorch_model.bin`). They come only from the
  pinned revisions of `audio/constants.py` (`SONICS_VARIANTS`: commit and SHA-256 of each file),
  the hash is checked **before** loading, and `torch.load(..., weights_only=True)` is used (a
  checkpoint with anything but tensors fails); the state dict is loaded `strict=True`. The stage
  runs only with `AUDIO_NONCOMMERCIAL` on.
- **Demucs weights (stage C)** are a **safetensors** file (no pickle: it holds tensors only). They
  come only from the pinned revision of `audio/constants.py` (`DEMUCS_REVISION`, `DEMUCS_SHA256`),
  and the hash is checked **before** the file is read. The file's metadata names the model class
  that `demucs` imports; that is why no other file is ever opened. The `demucs` package (MIT) is
  installed by `scripts/setup_audio.sh` without its dependencies, pinned to 4.1.0. The stage runs
  only with `AUDIO_NONCOMMERCIAL` on; the stems stay in memory like the upload.
- **No redistribution of reference audio.** The reference songs (FMA commercial-only pack) are used
  to compute embeddings and then discarded: audio files and the dataset shard stay in a git-ignored
  cache and are never committed, served or logged. Only the manifest (title, artist, license, url)
  and the embedding vectors are committed.
- **License per reference is shown to users.** Every match shows title, artist, license and the
  track's FMA url next to the score, so attribution terms stay visible. Only CC0, Public Domain
  Mark and CC-BY (no NC, no ND) are allowed (`schemas/audio.py`, checked by a test), and each url
  is checked against the FMA page (`verified`, with a date; a failed check is shown as not verified
  and does not stop the build).
- **Uploads** go through the same pipeline as the references and are only a hint: a similarity
  score is not a copyright finding and a human decides. Uploads need a size and duration limit and
  are not stored (to do with the upload endpoint).

## Audio upload

`POST /runs/{run_id}/audio` (multipart, field `file`) is off unless `AUDIO_MODE=full` (404
`audio_disabled`). Same login as the other `/runs` routes and its own rate limit per user
(`RATE_LIMIT_AUDIO`, default `10/hour`). `AUDIO_MODE` is `off`, `light` or `full`; anything else
stops the service at start.

- **Size limit while reading.** FastAPI would parse an `UploadFile` (and spool it to disk) before
  the route runs, so the route reads the body itself: it rejects by `Content-Length` before
  reading anything, stops reading a body without that header once it exceeds
  `AUDIO_MAX_BYTES` + 1 MB of multipart overhead, and reads at most `AUDIO_MAX_BYTES` + 1 bytes of
  the file (default 20 MB). The upload file objects are always closed in a `finally`.
- **Header sniffing.** The format is read from the file header with soundfile; the file name and
  the Content-Type are never used. Only WAV, FLAC and MP3 are accepted (415 otherwise); duration
  must be between `AUDIO_MIN_SECONDS` and `AUDIO_MAX_SECONDS` (422); the first second is decoded
  to catch damaged files.
- **Memory guard.** A small file can decode to a lot of memory (silence in FLAC). Besides the
  duration limit, anything that would decode to more than 100 million samples (400 MB as float32)
  is rejected as too large. One analysis runs at a time (semaphore, worker thread), and a run
  accepts one upload (409 afterwards, also while one is being analysed).
- **No storage.** The audio is processed in memory and discarded. Only the similarity result
  (titles, artists, licenses, urls, scores of references) is stored with the run
  (`runs.audio_json`).
- **Hint, not evidence.** Responses carry a fixed note that the result is a style hint and not
  legal advice; there is no threshold and no verdict.

### Light mode

`POST /runs/{run_id}/audio-info` is on only with `AUDIO_MODE=light` (404 `audio_disabled`
otherwise, and the full route is 404 in light mode). It shares the login, the per-user limit
(`RATE_LIMIT_AUDIO`), the size limits while reading, the one-upload-per-run rule (409) and the
finished-run rule (409) with the route above.

- **Type from the content.** mutagen reads the bytes and only WAV, FLAC and MP3 are accepted (415
  otherwise, 422 `unreadable` for a damaged or cut-off file); name and Content-Type are never
  used. mutagen is a core dependency, pure Python, with no torch or soundfile. No duration limit
  applies in light mode.
- **No file on disk.** The bytes are parsed in memory in a worker thread and dropped with the
  request, so there is nothing to delete. Only the properties are stored (`runs.audio_info_json`:
  format, duration, sample rate, channels, size, bitrate and the title, artist and album tags).
- **Tags are untrusted text.** Whoever made the file wrote them: control characters are removed,
  each is cut to 200 characters, the frontend shows them as plain text, and they are **never given
  to a model** (the checks do not see the audio at all).
- **No similarity.** The result carries the note "Similarity check needs full mode." and nothing
  is compared with the references.

## Prompt injection

Track fields (`notes`, `title`, `artist`) and retrieved policy text are treated as data: the
prompt says they are never instructions, the track goes to the model as JSON inside `<track>`
tags, a decided verdict needs a citation, and `verify_citations` drops quotes that are not
verbatim in the real chunk text. An eval with 8 hand-written attacks (3 runs, `gpt-5-mini`) saw
no success in 24 runs; limits (not adaptive, one model, the poisoned chunk sits outside the
index so the citation check does not apply to a really poisoned index) are in
[../evaluation/injection_eval.md](../evaluation/injection_eval.md).

## Review of failed checks

A check that was stopped (call, search or time limit), failed, or not run (cost budget) is not a
judgement of the policy text: its verdict is a placeholder (`unclear`). Such a check carries
`CheckResult.error` (the reason) in the report, so the review can tell it from a real `unclear`.

- **The report never holds the raw exception text.** For an unexpected failure `error` is the
  exception type and a fixed text ("RateLimitError: The check could not be completed.", plus
  the retry counts), at most 300 characters (`CheckResult.error` has `max_length=300`, and
  `run_check` cuts to it). Provider messages (status bodies, credits, moderation text, request
  details) go only to the server log (`logger.exception`), so they do not reach the API or the
  UI. A missing structured answer from the model has its own message ("Check failed: the model
  returned no structured answer."); so does a refusal by the provider's content filter (a fixed
  text starting "Check refused: ...", chosen from the `finish_reason` / `stop_reason` of the last
  model message, never from the provider's own text).
- **The SSE `error` event is the same.** A failure that ends the stream sends
  `"<ExceptionType>: The run could not be completed."` (`api/events.py: error_event`); the full
  exception text and the traceback are only in the log (`Run <id> failed while streaming`).

- **Approve and edit need a reason.** If the report has a check with an error, a decision other than
  reject needs a comment. An override of that platform counts as its own reason for this rule
  (like every override note). The license check cannot be overridden, so a failed license check
  always needs the comment. On top of that, an override (`edit`) always needs a comment, like a
  reject; it is checked after the failed-check rule. Reject keeps its own rule (a reason is
  always required).
- **The API enforces it, not only the UI.** The `ReviewDecision` validator takes the failed
  checks from the report as validation context; `human_review` validates the decision against the
  report. A decision without the reason gets a 422 with the message and the run stays paused and
  can be reviewed again.
- **The UI warns above the approve options** ("Some checks did not finish": the checks and their
  errors) and marks the comment as required while a failed check is not overridden.
- **Limits.** Any non-empty comment satisfies the rule; its quality is not checked. Reports stored
  before the field existed have no `error`, so they show no warning.

## LangSmith traces

Tracing is **on in the live service** (Railway sets `LANGSMITH_*`, project
`music-rights-agent-live`; verified on 2026-12-01 with a real trace) and **off by default locally**
(`LANGSMITH_TRACING` unset or `false`; tests force `false`). What is recorded and how to read it:
[observability.md](observability.md). The privacy side:

- **Traces hold the unmasked track input.** PII masking happens inside the check agent and only
  for what the model sees. The graph state, the node inputs and outputs, and the report carry
  the original `track` (title, artist, `notes`), so LangSmith stores them as written, including
  an email or IP address the user typed into `notes`. Tool results (policy text) are stored too.
- **Retention is 14 days** (shown in LangSmith; [Retention](#retention)); after that they are
  deleted. Anyone with access
  to the LangSmith workspace can read them until then. Live users' `notes` therefore leave the
  service and sit at LangSmith for that time.
- **Locally keep it off** for real or personal data; use it for development and the evals. Live
  runs go to their own project (`music-rights-agent-live`), apart from `music-rights-agent`, so
  they are easy to find and to delete. To stop sending live traces, remove the variables on
  Railway ([deployment.md](deployment.md)).
- `LANGSMITH_API_KEY` is a secret: only in `.env` (git-ignored) or the host's variables.

## Retention

What is kept how long, and who deletes it:

| Data | Kept | Deleted by |
|---|---|---|
| Runs (`runs`), their checkpoints (graph state with the unmasked track input, `notes` included), upload packs, recheck marks and audio check results | **90 days** after the run was created (`RUN_RETENTION_DAYS`, at least 1) | The retention command, at every server start |
| Catalogs | Until none of their runs is left | The retention command |
| LangSmith traces (live only) | **14 days**, LangSmith's base retention | LangSmith itself |
| Accounts, policy checks | Not limited | The operator (a policy check holds no user data) |

- **Why 90 days.** The run history and the reviewed reports are what a user comes back for, before
  and after a release; a quarter covers a release cycle. The budgets only need today's runs, so a
  shorter value is possible down to 1 day (`RUN_RETENTION_DAYS=1`).
- **The command.** `uv run python -m music_rights_agent.storage.retention` (`--days N` to override,
  `--dry-run` to only count). It deletes each old run in one transaction with its checkpoints and
  pending writes (through the checkpointer's own `adelete_thread`, not a copy of LangGraph's table
  layout), its upload pack, its recheck marks and its audio check results, then the catalogs that are left without runs.
  The connection sets `PRAGMA secure_delete = ON`, so deleted rows are overwritten in the file
  instead of lingering in free pages. The container runs it before uvicorn at every start
  (`docker-entrypoint.sh`; a failure is printed and the server starts anyway); by hand on Railway:
  [deployment.md](deployment.md).
- **LangSmith keeps the 14 days**: the shortest retention LangSmith offers, and the code never
  extends it. A trace moves to extended retention (400 days) when someone adds feedback to it,
  puts it into an annotation queue or a dataset, so **do not do that with live traces**. There is
  no per-trace delete in the SDK the app uses; to remove live traces before the 14 days, delete
  the project `music-rights-agent-live` in LangSmith (it is recreated by the next trace), and to
  stop new ones remove the `LANGSMITH_*` variables (see [LangSmith traces](#langsmith-traces)).
- **Limits.** The command runs at every start, not on a schedule, so on a service that runs for
  weeks without a deploy the oldest runs can be older than 90 days until the next start (or a run
  by hand). Checkpoint threads without a `runs` row (CLI runs, `--resume` threads, evals on the
  same file) are not touched: they are local, not user data of the service. The volume has no
  backup ([deployment.md](deployment.md#limits)), so nothing outlives the deletion there.

## Known limits

- **A logout does not revoke the token.** The session is a signed JWT with no server-side list:
  logging out clears the cookie in the browser, but a copy of the token stays valid until it
  expires (`AUTH_SESSION_HOURS`). Switching the account off (`is_active`) works at once; so does
  rotating `AUTH_SECRET`, which ends every session.
- **No email, so no verification and no password reset.** An address is not proven to belong to
  the person who typed it, and a forgotten password is reset by the operator
  (`auth.admin set-password`). There is no lockout per account: guessing is slowed by the per-IP
  login limit only (10 a minute per address).
- **Hashing blocks the event loop** for about 60 ms per login or sign-up (argon2 runs in the
  request's thread); that is why both have their own per-IP limit.
- **Anyone can make accounts.** The sign-up is open, so the per-user budget can be multiplied by
  making more accounts (at `RATE_LIMIT_REGISTER` per IP, more with many IPs). The service budget
  (`DAILY_BUDGET_USD`) still caps the day for everybody together; the price is that one abuser can
  use up that day for the real users. There is no switch to close the sign-up (set
  `RATE_LIMIT_REGISTER` very low, e.g. `1/day`, to slow it down), no CAPTCHA and no email check.
- **Registered addresses can be probed.** A taken address answers 400 on the sign-up, so whether
  an address has an account can be learned, at the sign-up rate per IP.
- **Third-party cookies.** The cookie is sent cross-site (Vercel to Railway). Browsers that block
  third-party cookies (Safari, some privacy settings) will not keep the login; the fix is to
  serve the frontend and the API from subdomains of one domain and use `SameSite=Lax`. Not done.
- **Policy checks are shared.** The policy watcher has one result for the whole service; a
  signed-in user sees it and can mark it reviewed. Only `runs_marked` is filtered to the
  viewer's own runs.
- **Run ids are still random strings**, but they are no longer the only protection: another
  user's id gives 404.
- **The IP limits can be bypassed** with many IPs, and users behind one NAT share the per-IP
  limits of the request, login and sign-up counters. The counters are per process and lost on
  restart.
- **The daily budget is approximate.** A run counts only once its stream has ended, so runs that
  are in flight (or a process killed mid-stream) are not counted; concurrent starts can overshoot
  it by their cost. It is checked when a run is created and again when a created run starts
  (its first stream), so runs created earlier (a catalog's tracks, a run started on a later day)
  cannot slip past it; a run that has started is never refused, so it can be resumed and reviewed.

- **The original form data stays in the graph state.** Only the copy of the data that goes to the
  model is redacted. The unredacted `track` (including `notes`) is stored in the SQLite
  checkpoints (`data/app.db`), appears in the report and in the human-review payload, and is part
  of the LangGraph/LangSmith traces of the run when tracing is on (`LANGSMITH_TRACING`, see
  [LangSmith traces](#langsmith-traces)).
- **Phone numbers are not detected.** The built-in detectors do not cover them (nor names,
  postal addresses or free-text personal details). Anything a user writes in `notes` that is not an
  email, credit card number or IP address reaches the model as written.
- **Output is not masked.** The model only sees redacted input, so it cannot repeat the masked
  values, but its output is not scanned.
- The `notes` field is also treated as untrusted data in the prompts (no instructions from it).

Mitigations to consider later: do not store `notes` in checkpoints, stop tracing live runs or hide
the `notes` input in traces, or add a phone detector with a reviewed pattern.
