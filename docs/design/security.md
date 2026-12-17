# Security and privacy notes

## PII masking (model input)

The check agents (`graph/agent.py`) use LangChain's `PIIMiddleware` with the built-in detectors
`email`, `credit_card` and `ip`, strategy `redact` (`[REDACTED_EMAIL]`, ...). It is applied to the
model input only: the user message that contains the track data. Tool results (policy text, URLs,
quotes) are not touched, so citations stay verbatim. There are no custom word lists or regexes.

## API access and abuse limits

- **Access code.** All `/runs` endpoints need the header `X-Access-Code` (setting `ACCESS_CODE`),
  compared with `secrets.compare_digest`. A missing or wrong code gives 401. `/health` and the docs
  (`/docs`, `/openapi.json`) are public; Swagger shows the Authorize button.
- **Fail closed.** At startup the service refuses to run (`RuntimeError`, the code is never
  logged) if `ACCESS_CODE` is empty or shorter than 12 characters. The only way to run without a
  code is `AUTH_DISABLED=true` with an empty `ACCESS_CODE` (local development and tests; a warning
  is logged). A code that is set is always enforced, even with `AUTH_DISABLED=true` (a warning
  says the flag is ignored), so a flag left behind cannot switch off a configured code. If the
  startup check were skipped, the dependency still answers 401 to everybody when the code is empty
  and the flag is off (an empty header must not match an empty code).
- **Request limit on all `/runs` routes.** Every request to a `/runs` route counts against one
  per-IP counter (`RATE_LIMIT_API`, default `30/minute`, slowapi's limiter storage, one counter
  for all routes) **before** the access code is checked, so wrong codes count: guessing the code
  is slowed to about 30 tries a minute per IP. Over the limit gives 429 with `Retry-After`. The
  limit does not apply to `/health` and the docs. It is in addition to the two below.
- **Run and upload limits.** `POST /runs` is limited per client IP with slowapi (`RATE_LIMIT_RUNS`,
  default `5/hour`, in-memory counters, reset on restart). Over the limit gives 429. Requests
  rejected earlier (401, 422) do not count here (they do count for the request limit above).
  Behind a reverse proxy uvicorn must run with `--proxy-headers`
  (and a trusted `--forwarded-allow-ips`), otherwise every client has the proxy's IP. The Docker
  image of the backend starts uvicorn with `--proxy-headers` and `--forwarded-allow-ips` from
  `FORWARDED_ALLOW_IPS` (default `*`, which is only safe where nothing but the proxy can reach the
  port, as on Railway). Setup and a check after the deploy: [deployment.md](deployment.md).
- **Daily budget.** The cost of every run is stored in the `runs` table whenever its stream ends
  (paused, done, error or cut by a disconnect). `POST /runs` sums the cost of the runs created
  today (UTC) and answers 429 once it reaches `DAILY_BUDGET_USD` (default 2.0); no graph is
  started. This is on top of the per-run limit `MAX_COST_USD`. `POST /catalogs` makes the same
  check, and has its own per-IP limit (`RATE_LIMIT_CATALOGS`, default `2/hour`) because one
  upload creates up to 20 runs. A catalog also has a total budget (`CATALOG_BUDGET_USD`, default
  1.0): its tracks that have not started are refused with 429 once the catalog's runs reach it
  ([catalog.md](catalog.md)).
- **Policy watcher.** `POST /policy-checks`, `GET /policy-checks/latest`, `GET /policy-checks/{id}`
  and `POST /policy-checks/{id}/review` sit behind the same access code and request limit; the
  POST has its own per-IP limit (`RATE_LIMIT_POLICY_CHECKS`, default `2/hour`), one check at a time
  (409), and its model cost counts into the daily budget. The POST answers 202 and the check runs
  in a background task; the reviews are serialized by a lock and only mark runs (`run_rechecks`):
  they never edit a snapshot, a report or the index. It is the only code that fetches URLs: the
  URLs come from the snapshots' front matter, never from a request, and every hop (redirects
  included) must be https on a host that occurs in a snapshot URL, so it cannot be steered to
  other hosts or internal addresses. Size and time are capped; the page text goes to the model as
  untrusted data ([policy_watch.md](policy_watch.md)).
- **Input limits.** Free text is capped (title and artist 200, other tool name 100, notes 1000,
  review comment 2000, override note 1000 characters); lists are capped at the size of their enum.
  Longer input gives 422.
- **Documented errors.** Every route lists its 401/404/409/422/429 responses in `/docs` (the 429
  of the request limit on every `/runs` route); error bodies are `{"detail": "..."}`.
- **Tests.** `tests/api/test_security.py` walks the app's routes: every `/runs` route must answer
  401 without the code (and with a wrong one), and nothing outside `/runs` may be open except
  `/health` and the docs paths, so a new unguarded route fails the test.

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
`audio_disabled`). Same access code as the other `/runs` routes and its own rate limit per IP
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
otherwise, and the full route is 404 in light mode). It shares the access code, the per-IP limit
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
  returned no structured answer.").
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
- **Retention is 14 days** (shown in LangSmith); after that they are deleted. Anyone with access
  to the LangSmith workspace can read them until then. Live users' `notes` therefore leave the
  service and sit at LangSmith for that time.
- **Locally keep it off** for real or personal data; use it for development and the evals. Live
  runs go to their own project (`music-rights-agent-live`), apart from `music-rights-agent`, so
  they are easy to find and to delete. To stop sending live traces, remove the variables on
  Railway ([deployment.md](deployment.md)).
- `LANGSMITH_API_KEY` is a secret: only in `.env` (git-ignored) or the host's variables.

## Known limits

- **One shared access code.** Everyone who has it has the same access and can read every run
  (run ids are random but not secret per user). It cannot be revoked for a single person; rotate
  `ACCESS_CODE` for all. `GET /runs` (the history page) makes this plain: it lists **all** runs of
  the service, newest first, with title, artist, verdicts and cost, so everyone who has the code
  sees what everybody else checked, including unreleased track titles. There is no per-user
  history; treat the code like a team password and share it only with people who may see all
  runs. It is sent in a header, so use HTTPS, and a browser `EventSource` cannot
  set it (the frontend must stream with `fetch`).
- **The IP limits can be bypassed** with many IPs, and users behind one NAT share a limit (30
  requests a minute is generous for one person but not for a large group). The counters are per
  process and lost on restart. The code is only as strong as its owner makes it: the check
  enforces 12 characters, not randomness, and does not trim whitespace or fix the encoding of a
  non-ASCII code (finding 6 of `docs/reviews/2026-12-01-core-review.md`). Failed codes are not
  logged yet (finding 5).
- **The daily budget is approximate.** A run counts only once its stream has ended, so runs that
  are in flight (or a process killed mid-stream) are not counted; concurrent starts can overshoot
  it by their cost.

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
