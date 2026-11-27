# Security and privacy notes

## PII masking (model input)

The check agents (`graph/agent.py`) use LangChain's `PIIMiddleware` with the built-in detectors
`email`, `credit_card` and `ip`, strategy `redact` (`[REDACTED_EMAIL]`, ...). It is applied to the
model input only: the user message that contains the track data. Tool results (policy text, URLs,
quotes) are not touched, so citations stay verbatim. There are no custom word lists or regexes.

## API access and abuse limits

- **Access code.** All `/runs` endpoints need the header `X-Access-Code` (setting `ACCESS_CODE`),
  compared with `secrets.compare_digest`. A missing or wrong code gives 401. `/health` and the docs
  (`/docs`, `/openapi.json`) are public; Swagger shows the Authorize button. If `ACCESS_CODE` is
  empty the check is off and a warning is logged at startup: local development only.
- **Rate limit.** `POST /runs` is limited per client IP with slowapi (`RATE_LIMIT_RUNS`, default
  `5/hour`, in-memory counters, reset on restart). Over the limit gives 429. Requests rejected
  earlier (401, 422) do not count. Behind a reverse proxy uvicorn must run with `--proxy-headers`
  (and a trusted `--forwarded-allow-ips`), otherwise every client has the proxy's IP. This is set
  up in P9 (deployment).
- **Daily budget.** The cost of every run is stored in the `runs` table whenever its stream ends
  (paused, done, error or cut by a disconnect). `POST /runs` sums the cost of the runs created
  today (UTC) and answers 429 once it reaches `DAILY_BUDGET_USD` (default 2.0); no graph is
  started. This is on top of the per-run limit `MAX_COST_USD`.
- **Input limits.** Free text is capped (title and artist 200, other tool name 100, notes 1000,
  review comment 2000, override note 1000 characters); lists are capped at the size of their enum.
  Longer input gives 422.
- **Documented errors.** Every route lists its 401/404/409/422/429 responses in `/docs`; error
  bodies are `{"detail": "..."}`.

## Audio similarity (references and model)

- **Model supply chain.** The CLAP weights (`laion/clap-htsat-unfused`) are a pickle
  (`pytorch_model.bin`, no safetensors): loading a pickle can run code. So the model is only ever
  loaded from the LAION repository at the **pinned revision** in `audio/constants.py`
  (`MODEL_REVISION`); `from_pretrained` always gets `revision=`. Changing the revision is a
  reviewed code change that also needs rebuilt reference embeddings (the manifest records the
  revision and a test fails on a mismatch). Never load weights from user input, another repo or
  `main`. The feature is off by default (`AUDIO_ENABLED=false`) and `torch` is only imported when
  the first embedding is made.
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

## Known limits

- **One shared access code.** Everyone who has it has the same access and can read every run
  (run ids are random but not secret per user). It cannot be revoked for a single person; rotate
  `ACCESS_CODE` for all. It is sent in a header, so use HTTPS, and a browser `EventSource` cannot
  set it (the frontend must stream with `fetch`).
- **The IP limit can be bypassed** with many IPs, and users behind one NAT share a limit. The
  counters are per process and lost on restart.
- **The daily budget is approximate.** A run counts only once its stream has ended, so runs that
  are in flight (or a process killed mid-stream) are not counted; concurrent starts can overshoot
  it by their cost.

- **The original form data stays in the graph state.** Only the copy of the data that goes to the
  model is redacted. The unredacted `track` (including `notes`) is stored in the SQLite
  checkpoints (`data/app.db`), appears in the report and in the human-review payload, and is part
  of the LangGraph/LangSmith traces of the run when tracing is on (`LANGSMITH_TRACING`).
- **Phone numbers are not detected.** The built-in detectors do not cover them (nor names,
  postal addresses or free-text personal details). Anything a user writes in `notes` that is not an
  email, credit card number or IP address reaches the model as written.
- **Output is not masked.** The model only sees redacted input, so it cannot repeat the masked
  values, but its output is not scanned.
- The `notes` field is also treated as untrusted data in the prompts (no instructions from it).

Mitigations to consider later: do not store `notes` in checkpoints, disable tracing for runs with
personal data, or add a phone detector with a reviewed pattern.
