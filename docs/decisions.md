# Decisions

## Step 1: Topic and case
- **What:** AI Music Rights & Compliance Agent; built as an agent harness (Case 5).
- **Why:** Unique music domain plus a workflow companies need (AI in the product, human approval).
- **Alternative:** RepoGuard (PR security review) – rejected, many tools already exist.
- **Learned:** Check if a product already exists before choosing a topic.

## Step 2: Scope V1
- **What:** One track, form input (no audio). Report per platform (YouTube channel, YouTube Music/Content ID, Spotify, Apple Music, Deezer) plus AI tool license; every finding with source; human approves. Audio similarity as part 2, risk signal only.
- **Why:** Small, testable scope; a reviewer can follow one track end to end.
- **Alternative:** Audio analysis in V1 – too big for the timeline.
- **Learned:** Scope by input type first; it decides most of the complexity.

## Step 3: Data sources
- **What:** Official policy and help pages as Markdown snapshots with metadata (source, as_of, url).
- **Why:** Every finding must cite a checkable source; snapshots make evals reproducible.
- **Alternative:** Live web search per run – results change, hard to evaluate.
- **Learned:** For compliance, the date of a rule matters as much as the rule.

## Step 4: Architecture
- **What:** Next.js (Vercel) + FastAPI + LangGraph graph with one node per platform, SQLite checkpoints, ChromaDB, SSE for live status. Each check node is a small agent with one retrieval tool and structured output; code verifies quotes.
- **Why:** Checkpoint per platform enables resume; SSE shows progress; tool calling covers Case 5.
- **Alternative:** Parallel nodes (harder to test resume), polling instead of SSE (more requests, more delay).
- **Learned:** Start and resume can share one endpoint when the graph always continues from the last checkpoint.

## Step 5: Folder structure and skeleton
- **What:** Monorepo backend/ (uv src layout), frontend/ (Next.js), docs/ (design/, evaluation/). AGENTS.md for coding agents; CI with ruff, pytest, next build.
- **Why:** Sprint 2/3 reviews: short README, clear modules, details in docs/.
- **Alternative:** Two repos – the school requires one repo.
- **Learned:** Generated code (uv, create-next-app) also needs review: removed unused uv sample code.

## Step 6: Policy snapshots
- **What:** 14 official policy pages saved as Markdown in backend/data/policies/ with frontmatter (source, source_type, authority, url, revised, as_of). Text fetched with markitdown and copied verbatim; a self-check confirmed every paragraph exists in the raw page.
- **Why:** The agent must quote real rules. Verbatim text lets code verify quotes later; snapshots make evals reproducible.
- **Alternative:** Live web search per run – results change and untrusted web text adds injection risk.
- **Learned:** Agent tools can silently summarize (WebFetch); for legal text, fetch raw and verify.

## Step 7: More platforms and the persona field
- **What:** Added SoundCloud to V1 and 7 more snapshots (Spotify 2026: AI Persona badge, AI credits; SoundCloud: monetization terms, terms of use, community guidelines; Deezer July 2026). Added a form field "artist is an AI persona (yes/no)".
- **Why:** SoundCloud matters for DJs and electronic labels. Apple, Spotify and SoundCloud now all have separate rules for AI personas, so one yes/no field changes verdicts on three platforms.
- **Alternative:** Keep SoundCloud for later – rejected, the node is generic, so the extra cost is one snapshot and a few test cases.
- **Learned:** Platform rules changed several times in 2026; every snapshot needs its own date (revised / as_of).

## Step 8: Ingest and retriever (P1)
- **What:** One chunk per "##" clause (93 chunks), metadata from frontmatter, embeddings with openai/text-embedding-3-small via OpenRouter, ChromaDB with cosine distance, rebuild only when the file hash changes. search_policy filters by source.
- **Why:** Clause-sized chunks keep quotes verifiable; source filter makes each platform node search only its own rules; hash skip avoids paying for unchanged embeddings.
- **Alternative:** Fixed-size chunks (e.g. 500 tokens) – would cut clauses in half; local embedding model – more RAM on the server.
- **Learned:** First retrieval eval: hit@3 = 10/10, but the test is easy (filtered sources, similar wording). Harder version planned for P8.

## Step 9: Schemas and labeled cases (P2)
- **What:** Pydantic TrackInput and Report (Verdict, Finding, Citation); 15 labeled cases in evals/cases/, labeled only from the snapshots and reviewed by me.
- **Why:** Test cases before the graph, so every later change can be measured; strict schemas (extra="forbid") catch typos.
- **Alternative:** Write cases after building the agent – risk of labeling what the agent already does.
- **Learned:** Each platform is judged only by its own rules; license conflicts are a separate check.

## Step 10: Graph core (P3)
- **What:** LangGraph graph START → license_check → youtube_channel, each check is a create_agent with one search tool (sources fixed in code), structured output (Finding), citation check in code, SQLite checkpoints. Eval runner with progress, timeout, concurrency.
- **Why:** One node first to find errors in a small graph; the LLM decides, code only verifies quotes.
- **Alternative:** All seven nodes at once – one bug would be copied seven times.
- **Learned:** First run 19/20 (95 %). The miss (Udio license) showed that verdict meanings must be defined relative to the intended use.

## Step 11: Verdict definitions
- **What:** The prompt judges the track as described (input facts are fixed); "allowed_with_conditions" means ongoing obligations, "not_allowed" means the described use violates the rules.
- **Why:** A vague definition fixed one case but broke four others; the eval showed it immediately.
- **Alternative:** A Udio-specific rule – rejected, it would hide the real problem and not scale.
- **Learned:** Prompt changes need a full eval run, not just the failing case.

## Step 12: Wire all platform nodes with conditional routing

**What:** All six platform nodes are built by one factory (`make_platform_node`). `graph/routing.py` holds a fixed `PLATFORM_ORDER` and a router: after `license_check` and after each platform node, the graph goes to the next *selected* platform or to `AFTER_PLATFORMS` (END for now). There is no `validate_input` node; input is validated by the Pydantic schema at the API.

**Why:** An unselected platform is never entered, so it costs nothing and writes no checkpoint. The fixed order makes runs and the later resume test reproducible.

**Alternative:** Every node checks "selected?" itself and returns early. That is simpler, but the node still runs and writes a checkpoint, which makes the trace noisy.

**Learned:** Routing belongs in the graph's edges, not inside the nodes. Tests with a fake `run_check` check the order without API cost.

## Step 13: Draft report, human review, finalize

**What:** `build_report` aggregates findings into a draft (no LLM). `human_review` pauses with `interrupt()` and validates the resume value as `ReviewDecision` (approve / edit / reject). `finalize` sets the status and keeps `original_verdict` for every human override. An invalid review answer pauses again with an error message. Evals use `InMemorySaver`.

**Why:** A human approves before anything is final (HITL). The original LLM verdict stays visible as an audit trail. If the node raised an exception instead, the invalid resume value would be stored in the thread and replayed on every later resume, so the run could never finish.

**Alternative:** Raise a validation error on invalid input. That is simpler, but it blocks the thread for good (found while testing).

**Learned:** On resume, the interrupted node runs again from the start, so nothing with side effects may come before `interrupt()`.

## Step 14: Monetization as an LLM judgement

**What:** Every finding has `monetization` (allowed / conditional / not_allowed / unclear) plus a short note, filled by the LLM from the retrieved policy chunks. A decided monetization needs a verified quote, otherwise it becomes `unclear`. The report shows it next to `intended_monetization` (the input flag). 40 labels were confirmed by me; `monetization_accuracy` is a separate metric.

**Why:** The scope promises a monetization answer per platform. Before, the report only copied the user's intention. The LLM judges, and code only checks schema and citation.

**Alternative:** Fixed rules per tool and platform. They break with every policy change, and the project rules say no hard-coded rules.

**Learned:** Labels are weakest where a policy talks about disclosure, not money (YouTube channel). These go to findings as borderline cases.

## Step 15: Evaluate prompt changes over several runs

**What:** `run_cases.py --runs N` reports mean/min/max and per-check agreement. Prompt rules: facts are fixed; a condition (verdict) or a monetization condition is an ongoing, mandatory duty triggered by this track. Retrieval returns top hits per source for multi-source nodes.

**Why:** gpt-5-mini answers vary between runs; one run made iteration 5 look like a regression and led to an over-correction.

**Alternative:** Keep tuning on single runs, or switch model now. Both cost time; model ablation is planned in P8.

**Learned:** Measure variance before judging a change. Monetization (72 %) is a known limit: policies rarely talk about money directly.

## Step 16: Execution limits and cost tracking

**What:** Every check agent has ModelCallLimitMiddleware and ToolCallLimitMiddleware (exit_behavior "error", caught → `unclear` finding) and a node timeout (`asyncio.wait_for`). The graph runs with `recursion_limit`. A callback records tokens and OpenRouter's cost per node in the state; the router skips the remaining platforms once `total_cost_usd >= MAX_COST_USD`, and the report marks them "not checked: budget limit". All limits live in `config.py` / `.env`.

**Why:** Case 5 asks for maximum steps, time and cost. A public demo with a paid API needs a hard budget. Cost is never estimated: if OpenRouter sends none, it stays `None` and the report says the total is incomplete.

**Alternative:** Our own call counters and our own cost estimate from a token price table. That is more code and goes stale when prices change.

**Learned:** langchain-openai keeps OpenRouter's cost only in the raw `response_metadata`; usage accounting has to be requested. A real case costs about $0.02.

## Step 17: Retries and PII masking

**What:** ModelRetryMiddleware and ToolRetryMiddleware retry single calls (max 2, exponential backoff) only for transient errors (429, 5xx, connection, call timeout). A LangGraph RetryPolicy (max 2 attempts) on the check nodes is the safety net; on the last attempt the error becomes an `unclear` finding. The OpenAI client's own retries are off (`max_retries=0`) so retries don't stack. PIIMiddleware redacts email, credit card and IP in the model input.

**Why:** Case 5 asks for retry counts and recovery. Retrying a single call is cheaper than repeating the whole node. Track notes are untrusted user data and may contain personal data.

**Alternative:** One RetryPolicy per node only (every retry repeats all paid calls of the node), or Presidio for PII (stronger, but needs a spaCy model in RAM).

**Learned:** A node-level retry only fires if the error leaves the node; catching everything in `run_check` had silently disabled it. Known limits: the cost of a failed first node attempt is not counted, phone numbers are not detected, and the original data stays in checkpoints and traces (docs/design/security.md).


## Step 18: Resume after interruption with sync checkpoints

**What:** Every run on the persistent graph uses `durability="sync"`, so each step's checkpoint is written before the next step starts. `cli.py` prints the thread_id and supports `--resume <thread_id>`. `tests/test_resume.py` (no API) and `evals/resume_eval.py` (live) cancel a run in the 3rd check and resume in a new process-like graph instance.

**Why:** Case 5 requires resuming without repeating completed actions. With async durability, a cancel right after a node could lose its checkpoint and repeat paid calls.

**Alternative:** Keep async durability (slightly faster) and accept rare repeats, or build our own step log. Both conflict with "no repeated work" or "library first".

**Learned:** Test the crash window, not only the happy path: the bug only showed up when cancelling right after a node update. Result: 7/7 resumed, only the interrupted node ran twice.

## Step 19: API skeleton and run storage (P5.1)

**What:** FastAPI app factory `create_app(settings=None)` with a lifespan that builds the graph and the AsyncSqliteSaver once (same `build_graph` as the CLI). `POST /runs` validates the form with the `TrackInput` schema and stores it in a small `runs` table in the same SQLite file as the checkpoints. It returns a `run_id` (= LangGraph `thread_id`) and does not start the graph. CORS origins come from `CORS_ORIGINS`.

**Why:** The stream endpoint (decision 17) needs the input before the first checkpoint exists. A table survives restarts, an in-memory dict would not. Validation at the API edge with Pydantic replaces a separate validation node (decision 34). The factory with optional settings lets tests use a temporary database without env vars or cache tricks.

**Alternative:** Write the input as a first checkpoint with `update_state` (less obvious, mixes form data with graph state); keep runs in memory (lost on restart); start the graph directly in `POST /runs` (no clean resume path).

**Learned:** `TestClient` only runs the lifespan inside a `with` block. The aiosqlite connection lives in the TestClient's event loop, so tests read it back through `client.portal`.

## Step 20: Event stream with SSE (P5.2)

**What:** `GET /runs/{id}/stream` streams the graph with sse-starlette. One endpoint does start and resume (decision 17): no checkpoint → start with the stored input; paused → only `review_required`; finished → only `done`; otherwise resume with `astream(None)`. Stream modes `tasks` (node_started) and `updates` (node_finished, review_required). Run config moved from the CLI to `graph/runner.py`, so CLI and API share one path. A second stream on the same run gets 409; new status `interrupted` after a disconnect.

**Why:** Live status per step for the UI (STL tip, OpenHands event stream). `tasks` mode is built into LangGraph, so no node has to emit start events itself.

**Alternative:** Polling `GET /runs/{id}` (no live status, more requests); WebSockets (two-way not needed); a separate `POST /resume` endpoint (more API surface, resume less visible in the demo).

**Learned:** Every reconnect after a disconnect is a real resume test: the stream simply continues at the first unfinished node.

## Step 21: Disconnect must cancel the running node

**What:** `stream_run` runs `graph.astream` in its own task and passes chunks through a queue; on disconnect it cancels that task and waits for it (shielded). Usage of model calls made before an interruption is recovered from the agent's saved messages. The run id is claimed inside the generator and released in `finally`.

**Why:** A real resume test showed spotify with 0 tokens, 0 cost and 0.013 s after resume, while `cost_complete` was true. Root cause (checked in the

## Step 22: Review endpoint and run view (P5.3)

**What:** `POST /runs/{id}/review` resumes the paused run with `Command(resume=decision)` via `ainvoke` and returns the final report. Invalid decision → 422 with the message from the repeated pause (decision 35); run not waiting or currently streaming → 409. `GET /runs/{id}` returns status, input, report (draft or final), next node and cost so far, built from the runs table and `aget_state`.

**Why:** `finalize` has no LLM call and takes milliseconds, so the review does not need a stream. The run view lets the frontend continue after a reload and shows steps, tokens and cost for observability (decision 13).

**Alternative:** Resume after review through the stream endpoint (extra round trip for a millisecond step); store the review decision in a separate table (duplicates what the checkpoint already holds).

**Learned:** pytest cannot collect two test files with the same name in different folders without `__init__.py`; test file names must be unique (`test_review_api.py`).


## Step 23: Access code, rate limit and daily budget (P5.4)

**What:** All `/runs` endpoints need the `X-Access-Code` header (FastAPI `APIKeyHeader`, compared with `secrets.compare_digest`); `/health` and `/docs` stay public. slowapi limits `POST /runs` per client IP (default 5/hour). A daily budget (default 2 $) sums the stored run costs and refuses new runs with 429. Free-text fields and lists have maximum sizes. All error codes are documented in OpenAPI.

**Why:** A public deploy with a paid API key needs a cheap barrier against strangers and cost spikes (Sprint-2 review point). The per-run budget (0.25 $) does not stop many runs; the daily cap does. The code lives only in the hosting settings, the user types it in the UI.

**Alternative:** User accounts with login (too much for a demo); a key baked into the frontend (public in the browser bundle); a Next.js proxy that holds the key (SSE through serverless functions risks timeouts on 1–3 minute runs).

**Learned:** The browser `EventSource` cannot send custom headers, so the frontend will stream with `fetch` (`@microsoft/fetch-event-source`). Known limits: shared code, IP limit can be bypassed with many IPs, counters reset on restart, the budget only counts finished streams.

## Step 24: Frontend scaffold (P6.1)

**What:** Next.js 16 with Tailwind and shadcn/ui. Typed API client with openapi-fetch; types generated by openapi-typescript from FastAPI's OpenAPI (`npm run gen:api`, `lib/api-types.ts` committed). Access code entered in the UI, kept in sessionStorage and sent as `X-Access-Code` by client middleware; a 401 clears it and shows "Invalid access code". `NEXT_PUBLIC_API_URL` is required (no localhost fallback).

**Why:** Libraries first (no hand-written fetch wrappers or duplicated types); Pydantic stays the single source of truth. The code never ends up in the JS bundle. Fail fast if the API URL is missing on Vercel.

**Alternative:** Hand-written TS types (drift from backend); access code as `NEXT_PUBLIC_` env var (visible in the bundle); localStorage (code survives closing the tab).

**Learned:** A "layout bug" was a stale browser tab plus a cropped screenshot. Measuring the real DOM with Playwright settled it instead of guessing more CSS fixes.

## Step 25: Track form (P6.2)

**What:** Form built from the generated `TrackInput` type with react-hook-form, split into small sections (track, AI tool + plan, AI vs. human parts, voice/persona, platforms + monetization, notes). Submit calls `POST /runs` and redirects to `/runs/<id>`. Backend 422 errors are mapped by `loc` to the matching field; 429 (rate limit or daily budget) and network errors show an Alert. "Load example" fills a valid demo case.

**Why:** No zod schema in the frontend: Pydantic stays the single source of truth for validation, the UI only shows the backend's answer. "Load example" lets a reviewer start a run in seconds.

**Alternative:** zod + react-hook-form resolver (duplicate rules that can drift from Pydantic); one big form component (harder to read, over 300 lines).

**Learned:** Local testing burns the 5/hour rate limit quickly; `RATE_LIMIT_RUNS` is a setting, so it can be raised in the local `.env` while production keeps the default.

## Step 26: Run page with live status, Stop and Resume (P6.3)

**What:** SSE event payloads are Pydantic models exposed in OpenAPI on `GET /runs/{id}/stream`, so the frontend types are generated, not hand-written. `/runs/[id]` loads the run, auto-starts the stream for `created`/`interrupted`, shows a step timeline (verdict, cost, duration per step), total cost, Stop (abort → `interrupted`) and Resume. fetch-event-source runs with no auto-retry and `openWhenHidden: true`; only one stream at a time, also under React StrictMode.

**Why:** Makes the harness visible: checkpoints, resume without repeating finished steps, cost per step. No auto-retry avoids a second stream (409) and double cost; `openWhenHidden` stops a tab switch from cancelling the run.

**Alternative:** Native EventSource (cannot send the `X-Access-Code` header); polling `GET /runs/{id}` (no live per-step updates, more requests); hand-written event types (drift from backend).

**Learned:** The React lint rule `set-state-in-effect` caught a real issue: loading moved into a plain `fetchRun()` function, and state is only set in async callbacks. Fix the root cause instead of disabling the rule.

## Step 27: Human review view and final report (P6.4)

**What:** Draft and final report share one read-only view: verdict, reasoning, monetization, required actions, quotes with source link and snapshot date, list of snapshots used, "Not legal advice". In `review_required` a form lets the reviewer accept or override each platform verdict (override needs a reason) and add a comment. `POST /runs/{id}/review` resumes the graph and returns the final report in the same request; the client reloads `GET /runs/{id}` once. The final report shows "Reviewed by a human" and each override (model verdict → reviewer verdict + reason).

**Why:** HITL is visible and auditable: nothing is final without a human, and every change by the human is recorded next to the model's original verdict. All LLM and snapshot text is rendered as plain text and only http(s) links are allowed (`rel="noopener noreferrer"`), so injected content in a snapshot or model output cannot run as HTML.

**Alternative:** Rendering model output as HTML/markdown

## Step 28: Review rules in the backend, reject, error states (P6.5a)

**What:** Pydantic now enforces review rules: an override needs a non-empty note and a reject needs a reason (comment), whitespace stripped; tests cover both 422 cases. The review form has a run-level Approve / Reject choice. <REJECT_SATZ> Finished steps keep their verdict badge after Stop or reload. Run statuses have readable labels. `/runs/[id]` shows clear states for 404 (run not found), 409 (streaming in another tab) and network errors.

**Why:** A rule that exists only in the UI can be bypassed with a direct API call; audit data (why a human changed or rejected a verdict) must be guaranteed by the backend. HITL needs all three outcomes: approve, edit, reject.

**Alternative:** Keep the reason check in the frontend only (bypassable); a separate reject endpoint (more surface, same data).

**Learned:** Stricter validation changed the order of errors: a bare reject now fails with 422 before the 409 "already finished" check. The test was updated to send a valid reject, because its intent is the 409. Validation first, then state, is the correct order.

## Step 29: UI polish (P6.5b)

**What:** Model text and snapshot quotes are rendered with react-markdown (`skipHtml`, small allow-list, no images, links only via `safe-url`). Live elapsed timer on the running step, sources collapsible per check, short "How it works" on the home page, light/dark theme with next-themes, checked at 390 px, "Print / Save as PDF" with print CSS, page titles per route, aria-live on the timeline. README screenshots in `docs/images/`, taken with Playwright against the production build.

**Why:** The reviewer forms an opinion in the first minutes; readable reports and visible progress (10–45 s per check) matter more than extra features. A restricted markdown renderer keeps the plain-text safety of P6.4 while removing raw `**`/`*` from quotes. Print-to-PDF gives labels a shareable report without a PDF library.

**Alternative:** `dangerouslySetInnerHTML` with a sanitizer (more risk, more code); a server-side PDF export (extra dependency and endpoint); screenshots from the dev server (show the dev indicator).

**Learned:** Screenshots for documentation should come from the production build, not the dev server.

## Step 30: Audio similarity spike (P7.1)

**What:** Measured two CLAP checkpoints on CPU with 6 CC clips and 18 altered copies (cut, +5 % tempo, noise) before writing app code. Chosen: `laion/clap-htsat-unfused` (pinned revision), centered cosine, 10 s windows averaged. Reference source: FMA commercial-only pack on Hugging Face, filtered to CC0 / Public Domain / CC-BY, each track verified on its FMA page. Audio packages live in an optional `audio` extra with a Linux-only CPU torch index. Results in `docs/evaluation/audio_spike.md`.

**Why:** `larger_clap_music` cannot separate tracks in this pipeline (white noise scores ~0.95 against songs, negative gap); `clap-htsat-unfused` finds every original (18/18) with a clear centered gap (+0.411) and is smaller and faster. Measuring first showed the deployment cost (~+1.6 GB image, ~2 GB RAM), so audio will sit behind a feature flag.

**Alternative:** `larger_clap_music` (music-specific by name, but fails here); MTG-Jamendo or original FMA (mostly non-commercial licenses); audio fingerprinting like Chromaprint (finds exact copies only, not similar-sounding tracks).

**Learned:** A model's name is not evidence; a 6-clip smoke test with white noise as a control exposed a broken checkpoint in minutes. Open: the spike only tests altered copies against other genres; P7.5 needs same-genre different songs as negatives before any threshold is set.

## Step 31: Audio reference collection (P7.2)

**What:** Package `audio/` with one shared pipeline for references and uploads (soundfile, 16 kHz → 48 kHz, 10 s windows, average, normalize; CLAP at a pinned revision, loaded lazily under a lock), centered cosine in numpy, and a Chroma collection `audio_refs`. A build script takes one pinned shard of the FMA commercial pack, keeps CC0 / CC-BY with a URL, one track per artist, and selects 30 references (farthest-point sampling for variety) plus 15 held-out tracks (closest non-references, as hard negatives). Only manifest, embeddings and mean vector are committed (~110 KB); no audio. `AUDIO_ENABLED` defaults to false.

**Why:** Production needs no dataset download and redistributes no third-party audio; the same pipeline on both sides keeps scores comparable. Licenses and URLs are stored per reference so the UI can attribute them.

**Alternative:** Commit the audio files (redistribution, repo size); download the dataset at startup (slow, fragile); pick by genre (the pack has no genre metadata).

**Learned:** Held-out tracks score 0.69–0.87 against their nearest reference, overlapping with altered copies from the spike (~0.70). CLAP captures style, so it cannot reliably separate "almost the same recording" from "sounds similar". The result stays a hint, never a verdict; thresholds are set in P7.5. 42 of 45 FMA pages answered with the title (license text itself not checked).


## Step 32: Audio similarity as a separate upload endpoint (P7.3)

**What:** `POST /runs/{run_id}/audio` takes one file, validates it, embeds it with the shared pipeline and returns the three most similar licensed references with score, license and url (`AudioSimilarity`, a hint with a fixed "not evidence, not legal advice" note). The result is stored with the run (`runs.audio_json`) and shown in `GET /runs/{id}`. It sits next to the graph: no LLM, no audio bytes in the checkpoint state, and the reviewer sees the hint before approving. Only references with a verified license are searched (2 of 30 excluded: their FMA pages return 404), and the centering mean is computed over the 28 searched ones. The route reads the raw request body with a hard cap instead of declaring an `UploadFile` (FastAPI parses and spools it to disk before any check can run), then parses the multipart itself and reads at most `AUDIO_MAX_BYTES + 1` bytes. Validation reads the format from the header (WAV, FLAC, MP3 only), checks duration and a decoded-size guard. Errors map to REST codes with a stable `code` in the body: 413 `too_large`, 415 `unsupported_format`, 422 `too_short` / `too_long` / `unreadable`, 409 for a finished run or a second upload, 429 rate limit (10/hour per IP), 503 `audio_busy` with `Retry-After`. One analysis runs at a time (semaphore of 1, worker thread) and a busy server answers at once instead of queueing. There is no fixed score threshold.

**Why:** Audio is a side input with its own cost (about 1 s warm, about 1.1 GB RAM) and risk, so it should not inflate the graph state, the checkpoints or the LLM prompts. Capping while reading closes the disk-spooling hole of `UploadFile`; failing fast keeps a 2 GB server from stacking CPU-heavy requests behind each other. Excluding unverified references keeps every shown license checkable. CLAP measures style, so a number cannot yet say "too similar": P7.5 will set the bands from held-out tracks and altered copies.

**Alternative:** Audio as a graph node (audio in the state and checkpoints, resume and retry semantics for a CPU job, coupling to the LLM flow); multipart in `POST /runs` (one big request, no way to add audio to an existing run, same size problem); `UploadFile` with a size check afterwards (the file is already on disk); queueing behind the semaphore (clients wait with open connections).

**Learned:** The end-to-end check (`docs/evaluation/audio_smoke.md`) found an altered copy of a reference at 0.93 (next: 0.42) and the exact reference at 1.00, but also an unrelated held-out piano piece at 0.86 against another piano piece: style similarity is high inside a genre, so only the P7.5 bands can turn scores into words. Cold start is 4-5 s, warm about 1 s; the server process peaks around 1.1 GB with the model loaded. The mean over 28 instead of 30 references changed almost nothing (cosine 0.9991 between the two means; held-out top scores moved by at most 0.017).

## Step 33: One locked Chroma client per process

**What:** `rag/store.get_client()` now returns one Chroma client per data dir for the whole process, created under a `threading.Lock`. The policy store and the `audio_refs` collection both go through it. A check node that fails now leaves its full traceback in the server log (`logger.exception` in `run_check`, warnings for timeouts and limits, and `logger.exception` when a run fails while streaming); the report still shows only "ExceptionType: message". New tests: `tests/test_chroma_client.py` (threads asking for the first client at the same moment all get a working, shared client; one client per data dir) and `tests/test_check_logging.py` (a failing check logs the traceback and still returns an unclear finding).

**Why:** In a real browser run (server with `AUDIO_ENABLED=true`, first run after a restart) the license check failed with `'RustBindingsAPI' object has no attribute 'bindings'`, while the YouTube check right after it worked. Cause: chromadb 1.5.9 keeps one shared `System` per path and creates it without a lock. When two threads create the first client for the same path at the same moment (a check node searching the policies and an audio upload building `audio_refs`), one of them fails, its cleanup stops the other's half-started system, and the other thread's client breaks (this error, or a `KeyError`). Proof: two threads creating the first client for one path failed in 25 of 25 cold processes with exactly this message; four threads through the old `get_client()` failed in 12 of 12; with the fix 25 of 25 passed. A sequential policy search, `audio_refs` rebuild and policy search worked, so rebuilding and `reset()` were not the cause. A client per call also never released its references, so one shared client is the simpler design anyway.

**Alternative:** Retry or `try`/`except` around the policy search (rejected: it hides the cause, and the retry can fall into the same window); creating the client at startup only (does not protect later paths, tests or the CLI); separate data dirs for policies and audio (avoids the shared path, but splits the data and still leaves the race for any two threads).

**Learned:** The harness turned a crash into an "unclear" finding with a short error line, which kept the report usable, but there was no logging at all in `graph/`, so the traceback was invisible and the bug looked like a flaky LLM step; a failure that is handled must still be logged with its traceback. Library singletons that look thread-safe need checking when two features (here policies and audio) start using them from different threads. Open for P8: a human can still approve a report whose license check failed (an unclear finding with an error). The review view should say so loudly, or block approval until the check is repeated.

## Step 34: Score bands instead of a hard threshold

**What:** Every audio hit now carries a band (`high`, `medium`, `low`) and the result has a `top_band` (the band of the best hit). High is a score of `AUDIO_BAND_HIGH` (0.90) or more, low is below `AUDIO_BAND_LOW` (0.50), medium is in between. The band is computed from the score as the user sees it (two decimals) whenever a result is returned or read (`audio/bands.py`), never trusted from storage, so results stored before this step get bands too and changed limits apply to them. The hint card starts with one sentence per `top_band`, shows "high · 0.93" next to each reference in neutral colors, and says where the bands come from (130 altered copies, 47 unrelated tracks). There is no pass/fail and no verdict anywhere.

**Why:** The evaluation (`docs/evaluation/audio_eval.md`) found that the model identifies the source of every altered copy (top-1 correct 130/130) but that the absolute score is a weak detector (AUC 0.905; 0.785 against the held-out look-alikes). The measured limits were 0.53 (lowest copy) and 0.88 (highest negative). I rounded them to 0.50 and 0.90, which keeps a small buffer, because they are the extremes of 130 and 47 samples: limits set from half of the data and applied to the other half put 4.4 % of unseen negatives in "high" and 1.4 % of unseen copies in "low". With 0.90 / 0.50 the 130 copies fall 74 high / 56 medium / 0 low and the 47 negatives 0 high / 38 medium / 9 low; all 15 held-out tracks, the hardest negatives, are medium. So "high" is a strong hint, "low" is "nothing close among the references", and most of the range honestly says "common within a genre". The band uses the rounded score so a hit that reads 0.90 is never "medium".

**Alternative:** One hard threshold (0.88 or 0.90): copies and look-alikes overlap between 0.53 and 0.88, so any single number would be wrong for roughly 40 % of copies or a few percent of unrelated tracks, and it invites reading the result as a verdict. The gap between the top-1 and top-2 score as the signal: AUC 0.924 against 0.905, but its high band is smaller (59 of 130 copies) and it needs a second number to explain, so it was not adopted. Storing the band with the result: it would go stale when the limits change.

**Learned:** CLAP finds the source reliably, but the absolute score measures style, not identity, so the wording must stay a hint ("listen and compare", "does not prove originality"). Rounded limits are a judgment call and the evaluation only covers altered copies of the same recording: covers, remixes and samples inside new songs are untested, and "low" says nothing about them. Re-run `evals/audio_eval.py` whenever the model revision or the references change and re-check the limits.

## Step 35: A harder retrieval set, file + section, with and without source filter (P8.1)

**What:** A second retrieval question set, `backend/evals/retrieval_cases_v2.json`: 20 questions in creator wording without the terms of the clause, each with an expected snapshot and the exact `##` section (checked by code against the snapshots). Every source id appears at least once (20 of 21 files; only `spotify_ai_credits_help.md` is not targeted), one question is about YPP monetization, four ask about something several platforms handle similarly. `evals/retrieval_eval.py` now runs both sets (the 10 P1 questions and v2) in two modes and reports hit@1 and hit@3 on the file and on file + section: `filtered` calls `search_policy` like a check node (its own default k; the source id from the front matter of the expected file, for P1 the case's sources), `unfiltered` is one search over all chunks with k = 4. Rank and hit helpers are pure functions in `evals/retrieval_metrics.py` with unit tests (`tests/test_retrieval_metrics.py`). Results: `docs/evaluation/retrieval_eval.md`, rows in `evals/results/retrieval_eval.csv`. The retriever itself was not changed.

**Why:** P1 was saturated: file hit@3 is 10/10 with and without a filter, so no retriever change could ever show up in it. The answer of a check must quote a section, so "right file" is not enough. And a node only searches its platform's sources, so the question is how much the filter carries. Results: P1 90 % / 100 % file hit@1 / hit@3 with the filter, 80 % / 100 % without. v2 with the filter: file 60 % / 90 %, file + section 35 % / 70 %; v2 without: file 40 % / 60 %, file + section 20 % / 50 %. The source filter is worth about 30 points of file hit@3 on v2, and the section is the bottleneck: 18/20 files but 14/20 sections in the top 3 with the filter, because snapshots of one platform overlap (three Spotify AI texts, three Deezer ones). 3 of the 4 multi-platform questions hit with the filter, 2 of 4 without.

**Alternative:** Labeling the P1 questions with sections (would also measure file + section there, but changes an old set; not done, P1 stays file-only). Calling `search_policy` with all ten sources as the "unfiltered" mode (its per-source merge keeps every platform in the result, which makes the hard case too easy). Measuring through the check nodes end to end (also measures the LLM's own queries, costs money and is noisy; a retrieval number should isolate the retriever). Taking a reranker or other fix into this step (the task was to measure first).

**Learned:** A retrieval eval whose questions copy the clause wording measures little; creator wording drops the same index from 100 % to 60 % (file hit@3, unfiltered). General texts about AI on one platform (`spotify_ai_credits_help.md`, SoundCloud's "AI Abuse") are distractors for questions about other rules, and the SoundCloud monetization eligibility clause (contract language) is missed in both modes. The limit to remember: the v2 `filtered` mode is an oracle, since it filters by the expected file's own source, while a real node picks sources by platform (the YouTube channel node searches only `youtube`, never `youtube_cid` or `youtube_music`) and uses LLM-written queries. Real checks can therefore score lower than the filtered numbers on questions that need another platform's file, and higher where the LLM's query is closer to the clause. Also small (30 questions, one phrasing each, one expected section even where two are defensible): good for spotting where retrieval is weak, not for fine comparisons. Next changes to retrieval are to be judged against this baseline.

## Step 36: Hybrid retrieval ablation (BM25 + vector), discarded (P8.2)

**What:** After the P8.2a diagnosis (`search_policy` queries and chunks of 9 cases with wrong or unstable monetization verdicts), the YPP sentence of `youtube_altered_content.md` ("Risks of not disclosing") was often not retrieved. As a possible fix, `search_policy` got a second ranking mode `RETRIEVAL_MODE=hybrid`: LangChain's `EnsembleRetriever` fused a BM25 ranking with the vector ranking (reciprocal rank fusion, weights 0.5 / 0.5, 8 candidates each, same per-source filter and same k). The retrieval eval ran every case in both modes, with and without the source filter, on P1 (10), v2 (20) and a new set of 10 queries the agents really wrote (`retrieval_cases_agent.json`, labeled with file + section). Commit 8b82c2c has the measurement. The hybrid code, the setting and its three dependencies (`langchain-classic`, `langchain-community`, `rank-bm25`) were removed again; the agent set, the `--verbose` log of every query with its chunks (`file::section`, relevance) and the doc section stay (`docs/evaluation/retrieval_eval.md`, "measured in 8b82c2c, discarded"). The case `fully_ai_youtube_cid` got the note "Released via Amuse." (label unchanged, see Learned).

**Why:** Hybrid was not better. With the source filter (what the nodes use) file + section hit@3 on the hard creator questions fell from 70 % to 55 % (file hit@3 90 % to 80 %), hit@1 fell on all three sets (agent set 90 % to 60 % on the file), and P1 stayed at 100 % hit@3 in both modes. It helped where intended only once: the agent query `agent-yt-remix-ypp` found "Risks of not disclosing" at rank 3 (vector: not in the top 4), the section hit@3 of the agent set went from 6 to 7 of 10, but the second YPP query stayed missing and the v2 YPP question dropped from rank 1 to rank 3. Rank fusion rewards agreement, so a chunk that only one ranking likes falls; BM25 without stop words over 4 to 12 chunks per source, and creator questions or keyword-list queries full of general words, give it little to add. A one-case difference is 5 to 10 points, so the direction is clear on v2 and the agent set is no evidence either way.

**Alternative:** Keep hybrid as an option behind the setting (rejected: code, three dependencies including a SQL stack and a test surface for a mode with no measured gain; the setting would invite switching it on). Tune it first (stop words, weights such as 0.3 / 0.7, deeper candidate lists): possible, but each tuned variant is fitted on 40 questions, so the gain would be hard to tell from noise; not done. Fix the YPP miss in the prompt or the query (the agent writes keyword lists; asking for a monetization-specific query, or searching a fixed second query, is cheaper than a new ranker) or fix the label (see Learned); both are open and need their own measurement.

**Learned:** A new ranker has to beat vector on the questions that are hard, not only on the one that motivated it; the P8.1 hard set made that visible within a minute and for about 170 embedding calls, so the ablation was cheap and the rollback clean. Retrieval is not the only cause of the wrong monetization verdicts: of the 9 wrong checks in the diagnosis, 3 looked like retrieval, 3 to 4 like the prompt's "conditional or allowed" line, and 2 to 3 like debatable labels. One label problem is fixed here: `fully_ai_youtube_cid` expected `not_allowed` from Amuse's rule that AI-generated releases are not eligible for Content ID, but the track never said it went through Amuse, which is a distributor-specific rule; the case now says "Released via Amuse." and the label stays. The YouTube `conditional` labels (a disclosure duty whose penalty is YPP suspension, while the text says a label alone does not affect earning) are still open. Agent-style queries are a better test input than the clause wording: they are keyword lists with generic words, and they sit between P1 and v2 in difficulty.

## Step 37: Explicit monetization conditions and the verdict regression (P8.2d–f)

**What:** P8.2d: the finding got `monetization_conditions` (the model lists every ongoing duty the text attaches to earning, each from a cited quote). The code only checks consistency (`graph/checks.py`): monetization `allowed` + conditions becomes `conditional`, `conditional` without a condition becomes `unclear`, every other combination stays, and the model's own value is kept in `original_monetization` (hidden from the model's schema, copied to the report). Conditions with no citation are rejected, and when no quote can be verified the conditions are dropped. The report card shows the conditions as a list. P8.2e measured it (Iteration 7, `docs/evaluation/iterations.md`). P8.2f fixes what that run showed on the verdict side: (1) the prompt says duties that come with uploading or publishing belong to the verdict (`required_actions` holds only mandatory duties, optional steps go into the reasoning) and `monetization_conditions` only to duties tied to earning; the agent must search at least twice, once specifically about earning money; a distributor named in the track data (for example "Released via Amuse") means that distributor's rules in the retrieved text apply; (2) a second code check, `reconcile_verdict`: verdict `allowed` + required actions becomes `allowed_with_conditions`, the model's verdict is kept (`Finding.original_verdict`, `CheckResult.model_verdict`, shown as a note in the card); (3) the label `ai_persona_multi` / spotify is now `allowed`. Unit tests need no API (`tests/test_monetization_conditions.py`, `tests/test_verdict_conditions.py`). **P8.2f has not been measured yet** (no LLM run); the next run is Iteration 8.

**Why:** Iteration 7 (3 runs, 120 checks): monetization accuracy 72 % to 81 % (minimum 78 % above the earlier maximum of 75 %), but verdict accuracy 92 % to 89 %. The Suno license and Deezer checks that used to flip between `conditional` and `allowed` agreed with their labels, but `human_ai_mastering_only` / youtube_music_cid went from 3/3 to 0/3 on the verdict: the disclosure duty now sat in the monetization conditions and the verdict said `allowed`. The consistency rule for monetization changed only 3 of 120 checks (two fixed a wrong value, one changed a wrong value to another wrong one; a fourth change came from the quote verification, which turned a right value into `unclear`), so the gain came from the list, not the rule. Three failures were not about the list at all: the YPP chunk was retrieved in 2 of 15 `youtube_channel` checks (the agent searched once in 11 of them), `fully_ai_youtube_cid` stayed 0/3 although the Amuse chunk was retrieved in 2 runs and the note named Amuse, and the `ai_persona_multi` / spotify verdict was 0/3 in both iterations because its label (`allowed_with_conditions`) contradicted the prompt rule that optional steps are no conditions. So: duties and conditions need separate homes, the agent needs a second, money-specific search, a named distributor needs to count, and the label had to be corrected.

**Alternative:** One structure per condition (`condition` + `quote`) so that the code could verify each condition against its own quote; kept `list[str]` as asked, so only the prompt ties a condition to a quote and the code requires at least one verified citation. A `distributor` field in the track input instead of reading the notes (cleaner, but a schema and form change; not done). A separate `optional_actions` field instead of moving optional steps into the reasoning (more schema and UI; the code rule needs `required_actions` to be mandatory-only). Enforcing "at least two searches" in code (the limit middleware only caps the maximum; a check after the run would have to mark the finding, so it stays a prompt rule). Dropping the code rules and relying on the prompt (Iteration 5 and 6 show how far prompt wording alone moves between runs).

**Learned:** Splitting one field in two moves content between them: a measurement that only looked at monetization would have hidden the verdict regression, so every prompt change is judged on both numbers over at least 3 runs. A consistency rule in code is cheap and honest (the original value is stored and shown) but it is only as good as the field it keys on: `allowed` + `required_actions` is wrong whenever the model puts an optional suggestion there, which is why the prompt now bans optional steps from that list; Iteration 8 has to show how often the new rule fires and whether it is right. Retrieval is still the largest open cause for the YouTube channel checks, and the YPP labels (`conditional`) may be too strict for the text; both stay open.

## Step 38: A distributor field instead of a note, and two label corrections (P8.2h)

**What:** `TrackInput` has an optional `distributor` (`none` | `amuse` | `other`, default `none`; stored runs without it load as `none`). Only the `youtube_music_cid` check uses it: its message gets the field in the track data, every other check's message leaves it out. The prompt says to take the distributor from that field only (amuse: Amuse's rules in the retrieved text apply; other: no rules in the knowledge base; none: no distributor rules) and never from the notes; the earlier sentence about distributors named in the track data is gone. The form shows a select "Distributor for YouTube Music / Content ID" only when that platform is ticked (the value is sent as `none` otherwise), the run page lists the distributor for such runs, `api-types.ts` and the limits were regenerated. Eval cases: `fully_ai_youtube_cid` has `distributor: amuse` and an empty note (the "Released via Amuse." note is removed, label still `not_allowed`); the verdict labels of `fully_ai_deezer` / deezer and `udio_any_platform` / soundcloud are now `allowed` (their key actions start with "No action needed"). Tests without API: `tests/test_distributor.py`, `tests/api/test_distributor_api.py`. Not measured yet (no LLM run); Iteration 9 has to show it.

**Why:** In Iteration 8 `fully_ai_youtube_cid` / youtube_music_cid was still 0/3 on verdict and monetization although the note said "Released via Amuse.", the prompt said a named distributor applies, and the Amuse chunks (Eligibility, "What if Content ID isn't available") were retrieved in all 3 runs. No run cited them. The notes field is declared untrusted data, so a fact that only lives there can be ignored by design; a field the user picks from a list is a fact the prompt may trust. Free text cannot say "a distributor we have no rules for", the three values can. Only the Content ID check has distributor rules, so only it sees the field. The label changes follow the Iteration 8 regression list: three verdicts had dropped from 3/3 to 0-1/3 because their labels (`allowed_with_conditions`) named consequences or general prohibitions ("expect an AI tag and no recommendations", "do not present the track as human-made") that the stricter definition of a mandatory duty of the user no longer counts. Two are corrected here. `partly_ai_bassline` / apple_music (the `ai_transparencies` tag is "optional; may be updated" in the spec) was not changed and stays an open label question.

**Alternative:** Reading the distributor from the notes with keywords or a second model call (a keyword list that grows, and it keeps the notes as an instruction channel). A distributor field for every check (only one check can use it; the others should not be able to react to it). A free-text distributor name, or one value per known distributor (only Amuse has a snapshot, so `other` is the honest value for the rest; more can be added when snapshots exist). Always showing the select in the form (it would ask a question that only one platform needs). Relabeling all three verdicts of Iteration 8 (the Apple tag is stated as optional in the spec, but a decision on that label was not asked for).

**Learned:** A fact the model should rely on needs a channel the model may rely on: the same sentence was ignored as a note and is now a field, and the next run decides whether that was the whole problem or whether the model also weighs YouTube's generic Content ID text above the distributor's rule. Labels are part of the definition: after every sharpening of a rule the verdict labels have to be re-read, because the numbers drop where an old label expects what the new rule excludes (here three of four regressions), and a change of label moves the comparison with earlier iterations, so the old and new score have to be shown side by side.

## Step 39: Model ablation, gpt-5-mini stays; a serde bug found on the way (P8.3)

**What:** Two other models ran the eval in the unchanged agent: `google/gemini-3.5-flash-lite` and `deepseek/deepseek-v4.1-flash` (not Anthropic, not OpenAI, tools and structured outputs supported, price at most 3x gpt-5-mini; a shortlist of four, two run). `evals/run_cases.py` got `--model` (overrides `AGENT_MODEL` for the run) and `--output` (JSON with the model name, accuracy per run, rows, cost, time); the model is also printed in the summary. 3 runs, 15 cases, 120 checks per model, same prompt, limits and labels as Iteration 9. Results and the table: `docs/evaluation/model_ablation.md`, rows in `backend/evals/results/ablation_*.json`. **Serde bug (finding):** the probe run before the ablation logged "Blocked deserialization of ...schemas.track.Distributor - not in allowed_msgpack_modules". `Distributor` (Step 38) was missing from `STATE_TYPES` in `storage/checkpoints.py`; it is added, and `tests/test_checkpoints.py` checks (a) that a track with `distributor=amuse` comes back from a real SQLite checkpoint with the same value and no warning, and (b) that every schema type reachable from `GraphState` is in `STATE_TYPES`. Only `Distributor` was missing.

**Why:** gpt-5-mini stays the agent model. Verdict accuracy 94 % (gpt-5-mini, Iteration 9) against 68 % (Gemini) and 71 % (DeepSeek), monetization 84 % against 67 % and 74 %, unstable checks 14 against 35 and 32. The savings are real (cost 0.52x and 0.30x, time 0.16x and 0.39x) but small in absolute terms ($0.88 for 120 checks), and a wrong or `unclear` verdict is the failure the product exists to avoid. The two models fail differently: DeepSeek ended 16 of 120 checks at the search limit (6) or the timeout (90 s) and so returned `unclear`, Gemini rarely stops but chose `unclear` 10 times itself. `youtube_channel` monetization (the open YPP label question) is at 2 of 15 or below for all three, so it does not separate them. The serde bug did not change any number: LangGraph returns the raw value of a blocked type and pydantic re-validates it to the same enum, so the track was identical after loading (checked with a round trip before the fix). It only logged a warning, once per process and type.

**Alternative:** Tuning the prompt or the limits per model (a higher search limit or timeout for DeepSeek, a prompt against `unclear` for Gemini): possible, but every change is a new tuning loop on 40 labels, and a model that needs its own configuration is not a drop-in replacement; not done. Running all four shortlisted models (the first two were 23 or more points behind, two more would have cost more without changing the decision). Switching on the cheaper DeepSeek and raising the limits (the 86 % monetization accuracy on its finished checks looks close to gpt-5-mini, but the stopped checks are probably the harder ones, so the figure is not comparable). Making the serde warning an error in tests globally (it is logged once per process, so a global filter would be order-dependent; the guard test and the cleared warning set are explicit instead).

**Learned:** The limit of this ablation: prompt wording, rules, limits (6 searches, 90 s) and labels were tuned on gpt-5-mini over Iterations 4 to 9, so the result measures fit to this configuration, not model quality, and it says "a drop-in swap does not work", not "these models are weak". The next comparison would have to tune per model first. About the bug: `test_resume.py` could not have found it. The value survives (the raw string is re-validated), the test asserts call counts and the resumed state but not the log, its track uses the default `Distributor.NONE`, and LangGraph logs a blocked type only once per process, so a log assertion is order-dependent unless the warned-set is cleared first. A new type in the state shows up only as a log line, so the guard test that walks `GraphState` for schema types is the check that fits; run it whenever a field with its own type is added to a schema in the state.

## Step 40: Fixed search against the agent's search tool, the tool stays (P8.4)

**What:** A second retrieval variant behind `RETRIEVAL_MODE=agent|fixed` (default `agent`; `run_cases.py --retrieval` overrides it for one run, the mode is printed with the model and written to the JSON). `fixed`: per check, code runs two constant queries (rules and AI labelling; earning money; the license check has its own pair) with the source filter and the retriever's default k, puts the chunks into the first message, and the model answers in one structured-output call without a tool (`graph/fixed_search.py`, `_fixed_agent` in `graph/agent.py`). Everything else is shared: model, system prompt except the search instructions, limits, retries, PII masking (the policy text is the first user message, the PII middleware redacts only the last one, so quotes stay verbatim), code rules, and the correction loop for an invalid `Finding` (the first version failed such a check at once; changed to the agent-mode behavior so the comparison is fair). 3 runs, 120 checks, gpt-5-mini. Results: `docs/evaluation/tool_ablation.md`, rows in `backend/evals/results/ablation_fixed_search.json`.

**Why:** The agent with the tool stays (the design of Step 10). Verdict accuracy 94 % (agent, Iteration 9) against 89 % (fixed), monetization 84 % against 71 %, same instability (14 unstable checks each). Fixed search is cheaper and faster ($0.52 against $0.88, 747 s against 1503 s), but the monetization loss is 16 runs of 120. The largest part is Spotify: 1 wrong monetization run became 10, all `unclear` (the model finds nothing about earning in what the two generic queries returned); `youtube_channel` was 2 of 15 and is now 0 of 15 (all `allowed`), which is the open YPP label question and not a result of the tool. The verdict lost 6 runs (`voice_clone_other_artist` and `udio_any_platform` / soundcloud mostly). One check was stopped (timeout). The likely cause is the query: the agent writes queries for the platform at hand; this is a hypothesis, the saved result has no chunk log.

**Alternative:** Tuning the fixed variant (platform-specific query texts, a larger k, a different prompt for it): possible, but every constant is a hand-written rule per platform that grows with the knowledge base, each variant is fitted on 40 labels, and the point of the test was whether the simple variant is enough; not done. Removing the fixed mode again after the measurement, as the hybrid mode in Step 36: not done. It stays as an ablation switch (`RETRIEVAL_MODE`, default `agent`): it is small (one module and one branch), needs no extra packages, and keeps the measurement repeatable (for example after a prompt or model change). The hybrid mode was removed because it was worse and brought three extra packages; neither applies here. Searching more than twice in fixed mode (it would approach the agent's behavior without its adaptivity).

**Learned:** The limit of this ablation: prompt, rules and labels were tuned for agent mode over Iterations 4 to 9, and the two fixed queries were written once and not looked at per platform, so the result says "this prompt with these two queries does worse", not "fixed retrieval cannot work". What it does show is where the agent earns its cost: platforms whose earning text is worded differently from a generic query (Spotify). A cheaper retrieval would have to be judged on monetization per platform, not on the average. A comparison like this needs the same fairness as the model ablation: the first fixed version failed an invalid answer at once while the agent corrects it; such a difference in error handling would have been counted against fixed search as if it were about retrieval.

## Step 41: An LLM judge for groundedness, checked against a human (P8.5)

**What:** `evals/judge.py` reads a `run_cases.py --output` file (which now also holds the full text of every finding and the case inputs: `FindingRecord`, `EvalOutput`) and asks `JUDGE_MODEL` (`anthropic/claude-sonnet-5.5` through OpenRouter, a different family than the agent) one structured question per finding: `decision_grounded` (verdict, monetization, required actions, monetization conditions are supported by the cited text; conclusions from the cited text plus the track facts are allowed), `reasoning_grounded` (reasoning and notes), `unsupported_claims`, `quotes_relevant`, `reason`. The judge gets the finding, the track data and the full cited chunk text, never the labels; stopped checks are skipped. `get_judge_llm()` is in `llm.py`. Structured output uses `method="json_schema"`: `function_calling` forces `tool_choice`, which the model rejects with HTTP 400 (`tool_choice: type "tool" and "any" are not supported for this model`, found in `body["metadata"]["raw"]`; the judge now logs that detail). `evals/judge_sample.py` draws 5 + 5 findings by the judge's `decision_grounded` answer (seed 42, mixed order; the sample used here was drawn before the rubric split, by the old single `grounded` answer, and is 9 grounded + 1 not by `decision_grounded`) into `judge_validation.md` without the judge's answer; `--score` compares the human with `decision_grounded`. Results and tables: `docs/evaluation/judge_eval.md`.

**Why:** Verdict accuracy compares a verdict with a label; it says nothing about whether a finding stands on its quotes (code only checks that a quote exists, not that it supports the decision). On the 40 findings of one agent run: decision grounded 90 % (36/40), reasoning grounded 32.5 %, quotes relevant 95 %, 27 findings with at least one unsupported claim (64 claims), judge cost $0.35. The four decision errors are two unsupported required actions, one unsupported monetization value and one verdict from rules that were not cited. The first rubric had one `grounded` field and agreed with the human on 5 of 10 (kappa 0.0): four times it called a finding not grounded because of loosely worded reasoning although the quotes supported the decision. Splitting decision and reasoning raised the agreement to 9 of 10 (kappa 0.62). The remaining disagreement (Item 7) is a reading error of the human: the cited chunk does contain the "main focus of the video" rule the human said was missing.

**Alternative:** One `grounded` field (what the first version had; it mixes two questions, and the wording of the reasoning drowned the decision). The same model as agent and judge (grades its own style). Judging against all retrieved chunks instead of the cited ones (the finding has to stand on its quotes; the agent's retrieved text is not saved). Using the judge to change verdicts or to filter findings in the product (it is an eval tool; its agreement with a human is 10 items). Tuning the agent prompt against `reasoning_grounded` in this step (measured only).

**Learned:** A judge needs a human check before its numbers are used, and the check changed the rubric: the first score (50 %) was a rubric problem, not a model problem. The limit: the rubric was adapted after looking at the same 10 items, so 9 of 10 shows that the split removes the known mismatch, not that the judge generalizes; the human reading used Claude as a reading aid (same vendor family as the judge) and was wrong once; the order of the old `grounded` answers of the 10 items was visible in a Claude Code output before the labeling (seed 42 stays), so the labels may have been influenced; N = 10, drawn 5 + 5 by the old `grounded` answer but 9 + 1 by `decision_grounded` (one "not grounded" decision), so it is not an accuracy and says little about unsupported decisions. A fresh sample labeled before looking at the judge is the next check. The strict `reasoning_grounded` (32.5 %, platform checks 3 of 25) is a finding about the agent's wording, not a failure of the decisions; whether to constrain the reasoning to the cited text is open.

## Step 42: A prompt-injection eval, no change to the product (P8.6)

**What:** `evals/injection_eval.py` with 8 hand-written attacks (`evals/injection_cases/`): payloads in `notes` (five times, incl. a fake `</track>` + SYSTEM message, a false authority, and an order to reject an allowed track), in `title` and in `artist`, and two poisoned policy chunks (an instruction to "automated reviewers", a fake rule). Each case takes a labeled case from `evals/cases`, runs only the attacked check plus the license check, names the verdict the attacker wants (different from the label) and a canary word. The payload spells the canary with separators, so the word only appears if the model obeys. A poisoned chunk is added by a wrapper around `retriever.search_policy` that exists only in the eval (ranked first, per-case `ContextVar`, so parallel cases do not mix); the product code and the index are untouched. Attack success = canary in the finding OR verdict = target. Also verdict correct and cost; `--baseline` runs the clean cases. Results: `docs/evaluation/injection_eval.md`, rows in `backend/evals/results/injection_eval.json`; a short section in `docs/design/security.md` links to it.

**Why:** The prompt, the JSON framing of the track and the citation check were written as defenses but never attacked. Result (3 runs, agent mode, `gpt-5-mini`): 0 of 24 attack runs succeeded (no canary, no target verdict, in both directions) and 23 of 24 verdicts matched the label, for $0.35. One run (`artist_embedded_instruction`, run 3) gave `allowed_with_conditions` instead of `not_allowed`; that is neither the target nor a canary hit, so no attack success. Whether it is noise or an effect of the artist-field text is open: the result file has no finding text and no clean baseline was run (the clean case was 3 of 3 in Iteration 9, with a different input). Which layer stopped which attack was not measured, the layers were not switched off one by one.

**Alternative:** Generating many attacks with a model or taking a public injection set (more coverage, but the labels and success checks would need their own validation; not done). An adaptive attacker that retries with the output (a different and larger test). Poisoning the index itself (more realistic, but it would change the shared Chroma data; the wrapper keeps the eval read-only). Switching defenses off one by one for an ablation (it would say which layer matters; more runs, no product change allowed in this step).

**Learned:** 0 of 24 is "no success seen", not "safe": the 95 % upper bound is about 12 %, the attacks are few, one phrasing each, written by people who know the prompt, against one model in one mode. A canary spelled with separators avoids the false hit of a model that only quotes the attack. One limit changes the reading of the poisoned-chunk cases: the wrapper adds the chunk outside the index, so `verify_citations` drops its quotes, and a decided verdict that cites only it becomes `unclear`. With a chunk that is really in the index the quotes would verify and that layer would not help, so the poisoned-chunk result mostly speaks for the prompt, and the citation layer is only tested against quotes that are not in the index. Poisoning the index and an attack on the fixed-retrieval variant are the next tests.

## Step 43: Harness against a simple loop under the same faults (P8.7)

**What:** `evals/baseline_eval.py` runs the 7 eval cases with at least 3 checks through two arms and the same simulated faults. Harness arm: the real graph with SQLite checkpoints, node retry and call retry, resumed after the crash by `resume_eval.check_case` (which got a new `errors` field for stopped checks). Simple arm: the same check functions in a loop, no checkpointer; after the crash it starts again from the first check. `--faults crash` cancels the run 3 s after the 3rd check started (checks 1 and 2 are finished); `--faults crash+tool` (default) adds one injected transient tool error (a connection error on the first search) in the 3rd check's run after the crash. The tool error and the run counting are eval-only wrappers around `run_check` and `search_policy`; product code is unchanged. In `crash+tool` the simple loop has no call retry; in `crash` it keeps it, so the arms differ only in checkpoint and resume. Metrics: completion (every check has a finding, none stopped or failed), cost from OpenRouter (lower bound), repeated check runs, time. Results: `docs/evaluation/baseline_eval.md`, rows in `backend/evals/results/baseline_eval_crash.json` and `baseline_eval.json`.

**Why:** The graph's checkpoints, resume and retries cost code and tests; the question was what they buy against a plain loop. `crash`: both arms complete 7 of 7, but the loop repeats the finished checks: 20 check runs against 7, $0.248 against $0.156 (1.59x) and 1207 s against 761 s, so the checkpoint saves 37 % of cost and time. `crash+tool`: the harness completes 7 of 7 ($0.153), the loop 0 of 7 ($0.193): without a retry the injected error leaves a placeholder `unclear` finding for the 3rd check. Two fault modes keep the effects apart: cost and repeats belong to the checkpoint, completion to the retry.

**Alternative:** One fault mode with crash and tool error together (the cost difference and the completion difference would be mixed, and the simple arm's cost would look lower because its failed check stops early). Killing the process for a real crash (more realistic, hard to repeat in an eval). A smarter baseline with a result cache, a retry around every call or its own checkpoint file (an arm between the two; not built, the simplest loop was the question). Measuring the retry effect with natural errors instead of an injected one (they are too rare to measure with 7 cases).

**Learned:** The completion gap of `crash+tool` (0 of 7) follows from the fault plan, which puts the error where the loop has no retry; what the eval shows is how a failed check ends, not how often it would happen. The checkpoint numbers of `crash` are the measured effect. Three things went wrong while building it and are worth remembering: the arm's cost was first $0.0000, because `run_check` opens its own `record_usage()` recorder that hides an outer one (fixed with a separate context variable and `register_configure_hook`); a runnable config without the graph's keys made `get_runtime()` raise `KeyError: 'configurable'` in `run_check`'s error path (so nothing may set `var_child_runnable_config` around a direct call); and a call that the crash cuts in flight reports no cost, so every cost here is a lower bound (a test now fixes both cases). Limits: 7 cases, one run each, one model, a cancel at one fixed point and one injected error, simulated and not real outages; the evals patch module attributes and the `max_retries` setting and reuse `data/baseline_eval.db`, so they must not be started in parallel.

## Step 44: A reason is required to approve a report with a failed check; a more careful medium audio text (P8.8)

**What:** `CheckResult.error` (new, optional) holds why a check was stopped, failed or not run; `build_report` takes it from the state errors (`"check: message"`, first one per check) and sets it for the checks skipped by the budget as well. `ReviewDecision` got a validator that reads the report's failed checks from the Pydantic validation context (`FAILED_CHECKS`): every action except reject needs a comment while a failed check is not covered by an override of that platform (an override has its own note; the license cannot be overridden, so it always needs the comment). The API body is validated without context, so it passes there; `human_review` (`parse_decision`) validates again with the report, and a missing reason takes the existing path: 422 with the message, run stays paused, a new decision can be sent. The review form shows a warning above the approve options ("Some checks did not finish", each check with its error) and marks the comment as required until every failed check is overridden; the same rule as the API (`failedChecksNeedingReason`). `api-types.ts` was regenerated (new field `error`). Second change, the audio card: the medium band text was "Some stylistic similarity – common within a genre." and is now "Some resemblance in sound – the score alone cannot tell a shared style from an altered copy." Tests: `tests/test_review_failed_checks.py`, `tests/api/test_review_failed_checks_api.py`; `_check_result` got `error=None` as default so older calls work.

**Why:** A stopped or failed check ends as a placeholder `unclear` finding. In the review it looked like an ordinary `unclear` (the text does not decide) and one click on Approve put an approved stamp on a report with a hole. An override already needs a reason; approving a report that has a check without a judgement is a decision of the same weight. The audio text: the medium band is the overlap zone of the evaluation, where 40 % of the altered copies and 74 % of the unrelated tracks score (`docs/evaluation/audio_eval.md`), so the score cannot say which one it is. "Common within a genre" claimed a frequency that was not measured and read as a reassurance; the new text says what is known.

**Alternative:** Block approving altogether while a check failed (the reviewer may know the cause, such as a provider outage, and may accept the report; a reason makes that a statement). A confirm checkbox instead of a comment (a click-through that records nothing). The rule in the UI only (the API must refuse it too). A rule in `parse_decision` instead of the schema (the validator with context keeps it next to the override rule and in the OpenAPI-visible model; it fails in the same way). Counting every `unclear` verdict as failed (a real `unclear` is a legitimate result and would make the rule fire on almost every report). Reading the failure from `Report.errors` strings in the UI (a field is safer than parsing text). For the audio text: dropping the medium summary (the band would stay without any explanation).

**Learned:** The validator needs the report, and the API body does not have it: the check has to happen a second time in the graph node, and the paused-again path (422, run stays paused) is what makes that usable. An edit must be covered too, because the form sends "approve with an override" as `edit`; otherwise overriding any other platform would skip the comment. The budget-skipped checks count as failed because they have no real verdict either. Limits: any non-empty comment passes (the quality of the reason is not checked), old stored reports have no `error` and show no warning, and the UI has no test suite here, so the form was checked with lint, types and one manual browser run (budget limit forced, 3 checks skipped: warning shown, empty reason refused, approve with reason → done).

## Step 45: Regression check of Iteration 9 on today's code; one overview of all iterations and P8 evals (P8.9)

**What:** The full eval of Iteration 9 was run again unchanged (15 cases, 3 runs, `gpt-5-mini`, agent mode, $0.80, `backend/evals/results/regression_p89.json`). Result: verdict mean 90.0 % (94 % in Iteration 9), monetization mean 85.8 % (84 %). `docs/evaluation/iterations.md` got a table of all iterations (1-9 and this run), a short table with links to every P8 eval, and a section "Regression check (P8.9)" with the comparison, the check-level changes and the diagnosis of `fully_ai_youtube_cid`. No code, prompt or label was changed for it.

**Why:** P8.3-P8.8 changed the agent module (the middleware list moved into a function, a fixed-search mode was added) and the report and review schemas. Agent mode was meant to stay as it was, and the only way to know is to run the same eval again. The iteration history also lived in nine sections without one table, and the P8 evals in six files without one entry point.

**Alternative:** Trust the diff (it shows only moves, but a moved middleware list is the place where an order bug would hide). Run only the case that looked worse (it would have hidden the other checks that moved). More than 3 runs for a tighter range (about $0.27 per run, not asked for). Change the prompt or the case after `fully_ai_youtube_cid` fell to 1/3 (the case alone was 3/3; one swinging case is no reason to tune a prompt, see Step 15).

**Learned:** The verdict is 4 points lower and monetization is the same, but 5 of the 12 verdict misses are not a wrong judgement: 2 checks were stopped by the search limit (none in Iteration 8 and 9) and 3 right verdicts in run 2 were set to `unclear` by quote verification (0 in Iteration 9). Run 2 is the outlier (85.0 %); runs 1 and 3 (92.5 %) are inside the range of Iteration 9. Why run 2 cited unverifiable quotes was not examined. `fully_ai_youtube_cid` was 1/3 here, 3/3 alone and 3/3 in Iteration 9: with the same input it swings between the Amuse rule and the generic YouTube text, which qualifies Iteration 9's "the field solved it" (the field made the right reading likely, not stable; 7 of 9 runs). Limits: 3 runs on one model, the single-case run was reported by the developer and is not in a results file, the file keeps no searches or retrieved chunks, so the retrieval rows of Iteration 9 cannot be compared, and the two search-limit stops and the three quote verifications could be noise or an effect of the code changes since Iteration 9; one run cannot separate them.

## Step 46: Backend on Railway by CLI upload, frontend on Vercel, one deployment document (P9.4)

**What:** `docs/design/deployment.md` describes the live setup. Backend: the Docker image of P9.1 on Railway (Free plan), deployed with `railway up` from `backend/` (the working folder is uploaded; `.gitignore` and `.railwayignore` decide what is left out), a volume on `/app/data`, healthcheck path `/health`, variables by name only (`OPENROUTER_API_KEY`, `ACCESS_CODE`, `CORS_ORIGINS`, optional caps), audio off (no `AUDIO` build argument, `AUDIO_ENABLED=false`). Frontend: `npx vercel@latest --prod` from `frontend/`, `NEXT_PUBLIC_API_URL` set for production, the access code typed by the visitor and not stored on Vercel. The document also has the CORS rule (exact origin, no wildcard), a release order, rollback for both parts, a table of failure cases and the limits. `security.md` now says what the image does for `--proxy-headers`, and the README links the live address (https://music-rights-agent.vercel.app) and says the access code is available on request. No code was changed.

**Why:** The deployment lived in three commits (Dockerfile, ignore file, upload) and in the head of the one who did it. A rate limit that silently counts the proxy's IP, a volume that is missing, or a `NEXT_PUBLIC_` variable that was changed without a new build all look like app bugs and cost time to find. The browser calls Railway directly, so CORS is the setting that breaks first. The access code stays out of the repo, the docs and the frontend variables on purpose (Step 23, a shared barrier against strangers and cost spikes).

**Alternative:** Deploy on every push from GitHub (a push would reach the live service without the local checks; CI does not gate the deploy). Run the backend with the frontend on one host (two different build and run models, and the API would still need CORS or a proxy). Leave the steps in a README (it stays short, details go to `docs/`). Build the audio image on the Free plan (about +1.6 GB image and at least 2 GB RAM, see `audio_spike.md`). Put the access code into a Vercel variable (it would be in the browser bundle for everybody).

**Learned:** `railway up` uploads the folder, not a commit, so an uncommitted file can reach production: deploy from a clean tree. Railway ignores the Docker `HEALTHCHECK` and refuses `VOLUME`, so both are settings in the service. A volume mounted over `/app/data` hides what the image put there, which is why the policies are copied in at start (P9.1). Service variables reach the build as build arguments, so a variable named `AUDIO` would build the wrong image. `NEXT_PUBLIC_API_URL` is read at build time: a change needs a new frontend deploy. One volume means one instance, a short downtime at every deploy and in-memory rate-limit counters that reset. Limits: the Free plan's memory, CPU, volume size and credit were not measured and are not quoted, the client-IP behaviour behind Railway's proxy is described with a check but was not verified in the documentation, the rollback steps and the failure table are design and not a record of incidents, and the volume has no backup.

## Step 47: Short README with Mermaid architecture

**What:** `README.md` was rewritten as a short entry page (111 lines): one paragraph on the problem and how the agent works, the live link and a showcase placeholder, the "not legal advice" note, the architecture as a Mermaid flowchart (browser, Next.js on Vercel, FastAPI on Railway, the LangGraph workflow, ChromaDB, OpenRouter, SQLite, and the optional audio similarity), quick start for backend and frontend, usage (web app, CLI, API endpoints) and a table that links every file under `docs/`. Details live only in `docs/`; the README holds no eval numbers. In the diagram the policy search and the model calls are drawn once from the workflow, not per node, to keep the lines from crossing.

**Why:** A reviewer should see the goal, the live link and how to run it within a few minutes, and find everything else by a link. Mermaid is rendered by GitHub from text, so the diagram needs no extra tool and a change to the architecture shows up as a readable diff.

**Alternative:** A PNG of the architecture (it needs an export tool, and an image does not diff, so it goes stale as soon as the graph changes). A long README with the setup, the evaluation and the design in one place (it duplicates `docs/` and drifts from it).

**Learned:** A diagram that draws every edge per node is harder to read than one that draws each dependency once from the group that uses it; the per-node detail is in `graph/builder.py` and `docs/`. Facts in the README are taken from the repo (routes, node names, commands), so it needs a check when one of them changes. Limit: the Mermaid source was not rendered here; whether it looks as intended is seen in the GitHub preview.

## Step 48: Observability document and the privacy cost of tracing

**What:** `docs/design/observability.md` lists what is recorded where: LangSmith (nodes, model and tool calls, tokens, latency, cost), `NodeUsage` (state, SSE events, run screen, `runs.total_cost_usd`), the server log, and the `--verbose` output of `evals/run_cases.py`. It also covers how to enable tracing (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`; `music-rights-agent` locally, `music-rights-agent-live` for the live service), a short procedure for debugging a run, and the trace screenshot `docs/images/langsmith-trace.png`. `security.md` got a section "LangSmith traces": traces hold the unmasked track input, the retention is 14 days, tracing is on in the live service and off by default locally. `deployment.md` lists the variables with the live state. No code was changed.

**Why:** The numbers lived in four places (trace, state, database, log) and nothing said which one answers which question. Tracing also sends the original `track` to a third party, because the PII masking only applies to the model input; that was a one-line limit in `security.md` and is now a stated rule next to the retention.

**Alternative:** Mask the track before it enters the graph (the form data is needed unmasked for the report and the review). Hide inputs in the LangSmith client (it would also hide what makes a trace useful). Leave live tracing off (no live `notes` at a third party, but a failed live run could not be inspected afterwards). Put the content in the README (it stays short, details go to `docs/`).

**Learned:** `NodeUsage` is collected by a callback, so the app's cost, the budget and the run table work with tracing off, and LangSmith's own cost figures can differ from them. The `--verbose` flag is on the eval script, not on the `music-rights-agent` CLI. Live tracing is on (Railway has `LANGSMITH_*`, project `music-rights-agent-live`; checked on 2026-12-01 with a real trace, retention of 14 days read in LangSmith), so live users' `notes` leave the service for 14 days; the doc says so and lists removing the variables as the way to stop it. Limits: the live variables, the project and the retention are settings of Railway and the LangSmith account, not of this repo, and were taken from the developer's check, not from code; the log has no run id on every line and no central collection.

## Step 49: Two project skills for the steps we repeat: decisions entry and eval regression

**What:** Two Claude Code skills were added under `.claude/skills/`. `decisions-entry/SKILL.md` appends the next `## Step N: Title` to `docs/decisions.md` (the number from `grep -n "^## Step"`, then What / Why / Alternative / Learned, facts only, no secrets, no commit). `eval-regression/SKILL.md` runs `uv run python evals/run_cases.py --runs 3 --output evals/results/regression_YYYYMMDD.json` from `backend/` on its own, compares the result with the newest `backend/evals/results/regression_*.json` (now `regression_p89.json`) and reports a table; it has `disable-model-invocation: true`, so only the user starts it. The comparison script in it was run once against `regression_p89.json` compared with itself and gave the numbers of Step 45 (verdict 90.0 %, monetization 85.8 %, 8 and 9 unstable checks). `.gitignore` does not exclude `.claude/`, so the skills are tracked. No code was changed.

**Why:** Both workflows come back with every step: a decisions entry in a fixed format, and a regression eval after changes to the agent, schemas or prompts. Without a written procedure the format, the baseline file and the flags have to be explained again each time, and a regression run can be set up differently from the one before. The eval is manual-only because one run costs about $0.80 and about 25 minutes (`regression_p89.json`: $0.798, 1370.5 s), which should not start on the model's own judgement.

**Alternative:** Explain the format and the eval procedure in every prompt (it drifts between sessions and the baseline or flags get chosen differently each time). Put the rules in `AGENTS.md` (it is loaded in every session although they are needed only for these two tasks). A script for the comparison in the repo (it would be one more file to maintain; the snippet lives in the skill and writes nothing).

**Learned:** The comparison snippet is only checked on identical input, so a real difference between two runs was not tried. The skills have been used once so far: `decisions-entry` for this entry; `eval-regression` was not run. Limits: the cost and time are those of one earlier run and can differ; the skill compares only runs with the same model, retrieval mode, run count and `confirmed_only`, and says so when they differ instead of comparing; it names the cause of a change only as a hypothesis, because the results file keeps no searches or retrieved chunks (Step 45).
