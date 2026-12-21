# Deploy plan: Vercel, Railway, Modal

Status: plan, written 17 December 2026. **Nothing here has been deployed.** The current live setup
(Railway Free + Vercel, browser calls Railway directly) is described in
[deployment.md](deployment.md); this plan changes two things and adds one:

1. **`/api` proxy on Vercel** (`frontend/next.config.ts`), so the session cookie is first-party
   and Safari keeps the login (today the cookie is `SameSite=None` and cross-site, which Safari's
   tracking prevention drops).
2. **Audio check on Modal** instead of on the Railway container: `AUDIO_WORKER=modal`
   (`ModalWorker`, `modal_audio/server.py`). The Railway image stays small.
3. A cost estimate, an env var table and a step list, so the first deploy is a checklist.

Everything marked **[M]** was measured in this repository, **[R]** read from a vendor page on
16-17 December 2026, **[E]** is an estimate or assumption that has to be replaced by a number
from the first deployment. Prices change: read the vendor pages again before committing money.

**Where the code is.** Everything is on `feat/integrate`: the proxy (from `feat/deploy`), the job
API and the stages (from `feat/audio-check`), and the Modal worker (`audio/modal_worker.py`,
`audio/remote_server.py`, `audio/worker_factory.py`, `modal_audio/server.py`). Step 1, the
merge, is done.

## 1. Architecture

```
Browser --https--> Vercel (Next.js pages)             same origin: the cookie is first-party
   |                 |
   |                 +-- /api/*  rewrite (BACKEND_URL) --https--> Railway (FastAPI, SQLite, Chroma)
   |                                                               |-- /app/data (volume)
   |                                                               |-- OpenRouter (models)
   |                                                               +-- AcoustID (fingerprint only)
   |                                                               |
   |                                          POST /check (audio, proxy token)  https
   |                                          NDJSON: one stage result per line  v
   +---------------------------------------------------------- Modal Server (AUDIO_WORKER=modal)
                                                                  CPU class: stages A, B, G (F)
                                                                  GPU class (T4/L4): C, optionally F
```

- **The browser never talks to Railway.** `NEXT_PUBLIC_API_URL=/api` makes `lib/api.ts` and the
  event stream call the Vercel origin; Vercel forwards `/api/x` to `<BACKEND_URL>/x`. The
  `Set-Cookie` of the login is then a cookie of the Vercel address. `proxy.ts` (the language
  middleware) already skips `/api`.
- **CORS stays configured but is no longer crossed.** The origin check of the unsafe methods
  (`api/security.py`) still compares the `Origin` header with `CORS_ORIGINS`; the browser sends
  the Vercel origin, which passes through the rewrite unchanged, so `CORS_ORIGINS` is the Vercel
  origin only (no preview or Railway address needed any more).
- **Cookie flags change** from `SameSite=None; Secure` to `SameSite=Lax; Secure`:
  `AUTH_COOKIE_SAMESITE=lax` (the default), `AUTH_COOKIE_SECURE=true`.
- **Audio.** The backend validates the upload (size, format, length), then sends the bytes to a
  Modal **Server** and reads results back as they finish. A Server has zero data retention for
  payloads; a Modal Function keeps inputs up to 7 days ([audio_licences.md](audio_licences.md),
  section 4, on the audio branch). Bands are computed by the backend on every read.
  Details: [audio_job_api.md](audio_job_api.md).
- **Privacy text.** With `AUDIO_WORKER=modal` the audio leaves the backend. The upload card and
  [security.md](security.md) must say so (sub-processor Modal, not stored) **before the first
  upload is opened to anyone**. That text is not written yet.

**Verified here [M]:** with a stub backend behind `next dev`, `POST /api/auth/login` arrived as
`POST /auth/login` with the `Origin` and `Cookie` headers unchanged, the `Set-Cookie` of the
answer came back, and a three-event `text/event-stream` arrived event by event, not at the end.
That is Next's own rewrite proxy, not Vercel's (see the first risk below). The production
build and the Playwright suite were not run for this change.

## 2. Monthly cost

### 2.1 Fixed parts

| Service | Plan | Price | What is included, what hurts |
|---|---|---|---|
| Vercel | Hobby | $0 | 100 GB Fast Data Transfer, 10 GB Fast Origin Transfer per month [R]; **non-commercial use only** [R, plans page: not re-read]; a Hobby team that exceeds a limit can be paused for 30 days [R]. Proxy timeout 120 s [R] (risk 1). |
| Railway | **Free** | $0 | $5 usage credit, no card [R]; per service 0.5 GB RAM, 1 vCPU, **0.5 GB volume**, 1 GB ephemeral disk, 4 GB image [R]; 1 project, 3 services, no custom domain [R] (a custom domain is not needed: only Vercel sees the Railway address); **sleeps after 5-10 min without outbound traffic**, wakes on the next request [R]. |
| Railway | **Hobby** | $5 | $5 usage included, so about $5 in total while usage stays under it [R]; up to 48 GB RAM, **5 GB volume**, no sleep, 50 projects [R]. Usage prices: RAM $10/GB-month, CPU $20/vCPU-month, volume $0.15/GB-month, egress $0.05/GB [R]. |
| Modal | Starter | $0 + compute | **$30 compute credit per month** [R: summary of the page, not the verbatim table], 250 containers and 10 GPU concurrency [R, same caveat]. Whether unused credit rolls over: not stated. |

**Railway usage, always on [E]:** 0.25 GB RAM and 0.1 vCPU on average is about
0.25 x $10 + 0.1 x $20 + 1 GB x $0.15 = **$4.65 a month**, so Hobby stays at **$5**. The 0.25 GB
and 0.1 vCPU are guesses: the only measurement is 147 MB resident for the API with audio on and no
model loaded, on a Mac [M, audio_smoke.md]; the container was never measured under load.

**Free or Hobby?** The Free plan's 0.5 GB RAM is a hard cap and nothing in this repository shows
that the API with Chroma and a streaming run fits in it. A run takes 80-170 s [M, resume.md], and
a request that wakes a sleeping service pays the start of the container (policy copy, index
check). **Recommendation: Hobby ($5) for the live demo; try Free first only to measure the
memory** (Railway's metrics tab during one multi-platform run: stay under 400 MB or take Hobby).

### 2.2 Variable parts

**LLM calls (OpenRouter), capped, not estimated.** Measured runs of the resume eval cost
$0.013-$0.024 each [M, resume.md, 7 cases, 1-3 platforms]. The caps bound the worst case:
`USER_DAILY_BUDGET_USD=0.5` per user and `DAILY_BUDGET_USD=2.0` for everybody, so at most
**$60 a month** if the cap were hit every day; a quiet demo is a few dollars.

**Audio check on Modal.** Rates [R, modal.com/pricing]: T4 $0.000150/s, L4 $0.000206/s, CPU
$0.0000131 per core-second (a core is a physical core = 2 vCPU), memory $0.00000222 per
GiB-second, Volume $0.09 per GiB-month, egress $0.04 per GiB. A GPU container also pays for its
CPU and memory (assumed [E]). `modal_audio/server.py` asks for 1 core and 8 GiB, which is
$0.0000309/s, so the container costs **CPU class $0.000031/s ($0.11/h), T4 $0.000181/s
($0.65/h), L4 $0.000237/s ($0.85/h)**.

**There are no measured T4 or L4 times.** What exists [M, audio_device.md, audio_job_api.md]:

| What | Where | Time |
|---|---|---|
| Stage C (Demucs, first 120 s of the track) | Mac mini M4, CPU / MPS | 54.2 s / 10.5 s |
| Stage C through the real stage function (searches of both stems included), 245 s upload | same | 65.5 s / 15.2 s |
| Stage F (detector) | same | 0.25 s / 0.08 s |
| Whole job of stages A, B, G | Mac (local worker) | 5-20 s, 13 s for G the first time (model load) |
| Imports, model loads, first call | Mac | about 4.3 s, 2-3 s, 1-5 s |

CUDA was never run. The table below therefore uses the **MPS time of stage C as a stand-in for
a GPU (15 s), and 30 s and 60 s as slower cases**, plus 10 s for the other stages. Replace it with
the `seconds` of each stage in the job JSON of the first real jobs (step 11).

Cost of one job = (cold start + job + idle window) x container rate. The cold start (container
start, image pull, imports, model loads) is **assumed 30 s [E]**. **The idle window is billed**:
a container keeps running `scaledown_window` seconds after its last request. A single job with
nobody following it pays the whole window.

| Class | Stage C | Job | Window | One isolated job | Jobs per $30 credit |
|---|---|---|---|---|---|
| CPU (A, B, G) | - | 15 s | 60 s | $0.0032 | 9,300 |
| CPU (A, B, G) | - | 15 s | 300 s | $0.0106 | 2,800 |
| T4 | 15 s | 25 s | 60 s | $0.0208 | 1,440 |
| T4 | 30 s | 40 s | 60 s | $0.0235 | 1,280 |
| T4 | 60 s | 70 s | 60 s | $0.0289 | 1,040 |
| T4 | 15 s | 25 s | 300 s | $0.0642 | 470 |
| L4 | 15 s | 25 s | 60 s | $0.0272 | 1,100 |
| L4 | 30 s | 40 s | 60 s | $0.0308 | 970 |
| L4 | 30 s | 40 s | 300 s | $0.0876 | 340 |

Reading it: a **60 s window** is the setting in `server.py`; 300 s makes an isolated GPU job about
three times dearer for a saving that only counts when jobs come in bursts. T4 beats L4 per job
unless L4 is more than about 25 % faster on Demucs (not known). Jobs inside the same window cost
only their own seconds ($0.005-$0.013 on a GPU class).

| Jobs a month (isolated, window 60 s) | 30 | 100 | 300 | 1,000 |
|---|---|---|---|---|
| CPU class | $0.10 | $0.32 | $0.97 | $3.24 |
| T4, stage C 30 s | $0.71 | $2.35 | $7.05 | $23.51 |
| L4, stage C 30 s | $0.92 | $3.08 | $9.24 | $30.79 |

Plus the Volume (a few GB of index, references and weights: about $0.3 a month at $0.09/GiB
[R]; the page also mentions an included amount, not checked) and egress (results are a few KB).
The per-user limit `RATE_LIMIT_AUDIO=10/hour` bounds one account at 7,200 jobs a month, which is
not a cost limit: **a daily budget for audio is not built** (audio_job_api.md, "Not done"). Until
it is, set a spending limit in the Modal workspace settings (step 9).

### 2.3 Summary

| Item | Cheapest start | Recommended demo |
|---|---|---|
| Vercel | $0 | $0 |
| Railway | $0 (Free, may not fit) | **$5** (Hobby) |
| Modal | $0 (inside $30 credit) | about **$0-$10** (a few hundred jobs, T4 or CPU only) |
| OpenRouter | pay as used, capped | typically a few dollars, hard cap $60 |
| **Total fixed** | **$0** | **$5 + usage** |

If stage C (Demucs) is left off (`AUDIO_STEMS=off`, `MODAL_AUDIO_STAGES=B,G`), nothing needs a
GPU and the audio check costs about a third of a cent per job.

## 3. Environment variables

Values of secrets are never written in this repository.

### Vercel (Production; both are read at **build** time, so change = redeploy)

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | `/api` |
| `BACKEND_URL` | `https://<service>.up.railway.app` (origin only, no path or trailing slash; the build fails on anything that is not an http(s) URL) |

### Railway

Everything of [deployment.md](deployment.md) stays, with these differences and additions:

| Variable | Value / meaning |
|---|---|
| `AUTH_SECRET` | `openssl rand -base64 48`, at least 32 characters; signs the session cookie; changing it logs everybody out |
| `ACCESS_CODE` | removed: the sign-up is open (email and password); delete the variable if it is set |
| `AUTH_COOKIE_SECURE` | `true` |
| `AUTH_COOKIE_SAMESITE` | `lax` (**remove** the `none` of the cross-site setup) |
| `CORS_ORIGINS` | `https://sorijigi.vercel.app` (the Vercel origin the browser shows; the alias only if people use it) |
| `OPENROUTER_API_KEY`, `DAILY_BUDGET_USD`, `USER_DAILY_BUDGET_USD`, `RATE_LIMIT_*`, `RUN_RETENTION_DAYS`, `LANGSMITH_*` | as in deployment.md |
| `AUDIO_MODE` | `check` (the job API; needs `feat/audio-check`) |
| `AUDIO_WORKER` | `modal` |
| `MODAL_AUDIO_URL` | `modal.Server.get_url()` of the deployed Server; must be `https://` |
| `MODAL_AUDIO_TOKEN` | a Modal proxy auth token, `wk-...ws-...` (workspace settings, Proxy Auth Tokens) |
| `MODAL_AUDIO_STAGES` | what the Server runs, e.g. `B,G` or `B,G,C`; must match the Server (below) |
| `MODAL_COLD_START_S` | optional, default 120: how long one request waits for a container that is starting |
| `AUDIO_NONCOMMERCIAL` | `true` only to state that the use is non-commercial (stages A, C, F; [audio_licences.md](audio_licences.md)) |

### Modal (secret `sorijigi-audio`, read inside the container)

| Variable | Value / meaning |
|---|---|
| `AUDIO_NONCOMMERCIAL` | `true` for the stages A, C, F |
| `ACOUSTID_API_KEY` | stage A (a fingerprint and the duration go to AcoustID, never the audio) |
| `AUDIO_STEMS` | `on` for stage C on the GPU class, else `off` |
| `AUDIO_DETECTOR` | `false`: stage F is off by default (it missed 98 % of the Suno tracks measured) |
| `AUDIO_DEVICE` | `auto` (CUDA on a GPU class, else CPU) |

In the shell that runs `modal deploy`: `AUDIO_MODAL_GPU` = `T4`, `L4` or empty (CPU class).
Modal also sets `DATA_DIR=/data` and `HF_HOME=/data/hf` (in the image definition).

## 4. Steps

Do them in this order; **1-4 cost nothing and change nothing live**.

1. **Merge** `feat/audio-check`, `feat/deploy` and the Modal worker: done on `feat/integrate`
   (20 December 2026; the worker's stage list now also accepts D).
2. **The backend image needs `soundfile`, not the audio extra.** `validate_upload` (called by the
   job route before the worker) imports `soundfile`; without it the route answers 503
   `audio_unavailable`. Today only the `audio` extra provides it, and that pulls torch. Add a
   small extra (for example `audio-validate = ["soundfile>=0.12"]`), re-lock, and install it in
   the Dockerfile (`uv sync --extra audio-validate`). **Not done** (it changes `uv.lock`).
3. **Run locally:** `cd backend && uv run pytest` and `uvx ruff check .`; `cd frontend && npm run
   lint && npm run build && npm run test:e2e`. None of these was run for this plan.
4. **Write the privacy text** (upload card, security.md): audio is sent to Modal, processed and
   not stored; fingerprint to AcoustID.
5. **Modal account:** `uvx modal setup`; in the workspace settings create a **Proxy Auth Token**
   and a **spending limit**; create the secret: `modal secret create sorijigi-audio
   AUDIO_NONCOMMERCIAL=true ACOUSTID_API_KEY=... AUDIO_STEMS=off` (typed so the values stay out
   of the shell history, or use the dashboard). Stage A2 (AudD, paid, off) would add
   `AUDIO_RECOGNITION=audd AUDD_API_TOKEN=...` there and `A2` to `MODAL_AUDIO_STAGES` on both
   sides; first read [audio_recognition_apis.md](../evaluation/audio_recognition_apis.md) section 4.
6. **Fill the Volume** (once, and after every change of the index; since 20 December 2026 the
   landmark index is the whole pack, 808 MB, and takes about 0.8 GB more RAM than the 496-track
   one: check the memory graph against the 8 GiB in `modal_audio/server.py`): the landmark index
   (`scripts/landmark_index.py build`), `data/audio_refs`, `data/audio_style` (stage G's set, from
   `scripts/style_refs.py build`; without it G falls back to the 28 references), and the model
   weights, then
   `modal volume put sorijigi-audio-data <local dir> /`. The weights can also download on the
   first start into `/data/hf` (slower first job; the pinned revisions in `audio/constants.py`
   are the only ones loaded).
7. **Deploy the Server:** `cd backend && AUDIO_MODAL_GPU= uvx modal deploy modal_audio/server.py`
   (CPU class first). Get the URL (`modal.Server.get_url()`), then check
   `curl -H "Authorization: Bearer wk-...ws-..." <url>/health` returns the stage list.
   `modal_audio/server.py` **has not been run against Modal**: expect to fix names or the image
   build on this step (the Modal docs were read, not executed).
8. **Railway:** create the project on Free or Hobby (section 2.1), add the volume at `/app/data`,
   healthcheck `/health`, set the variables of section 3, `cd backend && railway up`, check
   `/health`.
9. **Vercel:** set `NEXT_PUBLIC_API_URL=/api` and `BACKEND_URL`, deploy a **preview** first
   (`npx vercel@latest`), then production (`--prod`).
10. **Smoke test on the preview, in Safari and in Chrome:** sign up, log out, log in, reload (the
    session survives), one run with **three platforms** (see risk 1), then one audio check.
    Look in the cookie list: `session` is on the Vercel host, `HttpOnly`, `Secure`,
    `SameSite=Lax`.
11. **Measure and replace the [E] numbers:** the `seconds` of each stage in the job JSON, the
    billed seconds and cost in the Modal dashboard for 5 jobs (cold and warm), the memory graph
    of the Railway service during a run. Put them in this file.
12. **Switch on the GPU class** only if the numbers justify it: `AUDIO_MODAL_GPU=T4`, secret
    `AUDIO_STEMS=on`, `MODAL_AUDIO_STAGES=B,G,C` on Railway (a change of variables redeploys it).

Rollback: Vercel instant rollback, Railway redeploy of the last good deployment (deployment.md).
To take the audio check off Modal without a deploy of code: `AUDIO_MODE=off` on Railway.

## 5. Risks and what was not verified

1. **The event stream through Vercel's proxy.** A run takes 80-170 s [M] and Vercel's limits page
   gives a *proxied request timeout* of 120 s for Hobby [R]. The page does not say whether that
   is time to the first response byte or the whole duration, and says nothing about streaming.
   The backend sends events (every 25-60 s of a check) and a ping comment every 15 s
   (sse-starlette's default), so an idle limit is not reached. A cut stream stops the running
   node on Railway (the run is checkpointed, `resume.md`); since 20 December 2026 the run page
   reconnects by itself (`lib/use-run.ts`: it waits until the server released the run, then
   resumes it), so a cut at 120 s costs the node that was running, not the run. Step 10 tests it
   with a three-platform run. If cuts repeat: polling `GET /runs/{id}` instead of the stream, or
   a host whose proxy has no such limit.
2. **`Set-Cookie` through the rewrite.** Works in Next's own proxy [M]; Vercel's docs do not
   mention it. Step 10 checks the cookie in the browser.
3. **Client IP and rate limits.** Railway now sees Vercel's servers. Vercel forwards
   `X-Forwarded-For` with the visitor's address [R], and uvicorn trusts the header
   (`FORWARDED_ALLOW_IPS=*`), so per-IP limits should still tell visitors apart. Check as
   deployment.md says (two networks); if all visitors share one counter, set
   `RATE_LIMIT_API` higher or key the limit on the session.
4. **Modal Server details not found in the docs [R]:** streaming of a chunked response (the wire
   format is NDJSON, and `ModalWorker` also works if the proxy buffers the answer, but the card
   then fills at the end instead of stage by stage); a request-duration limit; the URL pattern.
   A cold Server answers **503** and does not queue [R]; `ModalWorker` retries 503, 429, 502,
   504 and failed connections for `MODAL_COLD_START_S` and never retries a stream that began.
5. **Idle billing** (section 2.2) and the cold start (assumed 30 s, unmeasured) decide the real
   cost. A job in a cold container takes the cold start on top of its own time; the card shows
   stages as they arrive, but the first one waits for it.
6. **`modal_audio/server.py` is untested against Modal.** `ModalWorker`, the server app
   (`audio/remote_server.py`) and the wire format are tested with fakes; the image build, the
   Volume layout and the Server decorator are not.
7. **Vercel Hobby is non-commercial and Modal stages A, C, F are non-commercial classes.** The
   deployment is consistent only as long as nothing is charged for. Selling access changes the
   plan (Vercel Pro $20, other licences).
8. **Railway Free** may not hold the API in 0.5 GB, and the 0.5 GB volume is small next to
   SQLite checkpoints (retention 90 days). Hobby has 5 GB.
9. **Prices are a snapshot.** Two third-party pages quoted other Modal rates (T4 $0.000164/s,
   L4 $0.000222/s) than modal.com/pricing did on 17 December; the vendor page was used.
