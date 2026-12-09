# Deployment

The backend runs on Railway (Free plan), the frontend on Vercel. The browser calls the Railway
API directly (`NEXT_PUBLIC_API_URL`), so Vercel only serves the pages. Both are deployed by hand
from the command line; there is no deploy step in CI (`.github/workflows/ci.yml` runs lint, tests
and the frontend build only). This file lists the steps, the settings and what can go wrong. No
value of a secret is written here.

```
Browser --https--> Vercel (Next.js pages)
   |
   +--https + X-Access-Code--> Railway (Docker image: uvicorn + FastAPI)
                                  |-- /app/data  (Railway volume: app.db, chroma/)
                                  +-- OpenRouter (models, embeddings)
```

## Backend on Railway

**Image.** `backend/Dockerfile`: Python 3.12 and uv, no audio extra (build argument `AUDIO=1`
would add it, see "Audio is off"), the server runs as the non-root user `app`, uvicorn listens on
`$PORT` with `--proxy-headers`. At start `docker-entrypoint.sh` copies the policies from the image
into `/app/data`, builds the Chroma index if it is missing or outdated (`rag/ingest.py`,
idempotent) and starts the server. The index needs `OPENROUTER_API_KEY` on the first start and
after a policy change (it embeds the policies).

**One-time setup** (Railway account and CLI installed):

1. `cd backend && railway login && railway link` (create or pick the project and the service).
2. In the service settings: add a **volume with the mount path `/app/data`**. Without it the
   SQLite files and the index are lost with every deploy.
3. Set the **healthcheck path to `/health`**. Railway ignores the Docker `HEALTHCHECK`. Give the
   first start enough time: the index build takes a moment (see "Failure cases").
4. Set the variables below (dashboard, or `railway variables --set "NAME=value"` from a shell
   that does not store the value in its history).
5. Do not set a variable called `AUDIO`: Railway hands service variables to the build as build
   arguments, and `AUDIO=1` would build the audio image.

**Variables** (names only; defaults are in `config.py`, examples in `backend/.env.example`):

| Variable | Needed | Meaning |
|---|---|---|
| `OPENROUTER_API_KEY` | yes | Models and embeddings. The container stops at start if the index has to be built without it. |
| `ACCESS_CODE` | yes | The shared code of `/runs` (`X-Access-Code`), at least 12 characters. The service does not start without it (or with a shorter one) unless `AUTH_DISABLED=true`, which is for local development only: never set it here. |
| `CORS_ORIGINS` | yes | The frontend origin, see "CORS". |
| `DAILY_BUDGET_USD` | no | Daily cap of all runs (default 2.0). |
| `RATE_LIMIT_RUNS`, `RATE_LIMIT_API`, `MAX_COST_USD` | no | Runs per IP and hour (default `5/hour`), all `/runs` requests per IP including wrong codes (default `30/minute`), cost cap per run (default 0.25). |
| `AUDIO_MODE` | no | Leave unset (`off`) or `light` (see below); never `full` here. |
| `LANGSMITH_API_KEY`, `LANGSMITH_TRACING`, `LANGSMITH_PROJECT` | no | Tracing. **On in the live service** (`LANGSMITH_TRACING=true`, project `music-rights-agent-live`; checked on 2026-12-01 with a real trace). Traces hold the unmasked track input and are kept 14 days: [security.md](security.md#langsmith-traces). Remove the variables to stop sending traces. |

`PORT` is set by Railway. `DATA_DIR` (`/app/data`) and `FORWARDED_ALLOW_IPS` (`*`) have defaults in
the image. Changing a variable makes Railway redeploy the service.

**Deploy:** from `backend/`: `railway up`. The CLI uploads the working folder, not a git commit:
`.gitignore` and `backend/.railwayignore` decide what is left out (`.env`, `.venv`, tests, local
databases, the Chroma folder). Deploy from a clean, committed tree, or the image contains files
that no commit has. Follow the build with `railway logs` and check
`curl https://<service>.up.railway.app/health`: `{"status": "ok", "audio_mode": "off"}`.

**Audio is off or light.** The audio similarity (`AUDIO_MODE=full`) needs the `audio` extra (CPU
torch, the CLAP model, about +1.6 GB image) and at least 2 GB RAM (`docs/evaluation/audio_spike.md`).
That does not fit the Free plan, so the image is built without it and `AUDIO_MODE` is never `full`
here: `/health` reports the mode and the frontend shows only what it allows. `AUDIO_MODE=light`
needs only the core install (mutagen reads duration, format and tags; no similarity), so it can be
set on the Free plan; its memory use there was not measured. The old `AUDIO_ENABLED` variable is
ignored: remove it, or the audio stays off.

## Frontend on Vercel

The frontend folder is linked to a Vercel project (`frontend/.vercel`, not in git).

1. **Variable:** `NEXT_PUBLIC_API_URL` = the public Railway URL, with `https://`, no trailing
   slash. Set it for Production (dashboard, or `npx vercel@latest env add NEXT_PUBLIC_API_URL
   production`). Next.js writes `NEXT_PUBLIC_` values into the bundle **at build time**: after a
   change, deploy again, a restart is not enough. Without it the app throws "NEXT_PUBLIC_API_URL
   is not set" in the browser (`lib/api.ts`).
2. **Deploy:** from `frontend/`: `npx vercel@latest --prod`.
3. The access code is not a Vercel variable. Visitors type it in the page; the browser keeps it
   and sends it as `X-Access-Code` (`lib/access-code.ts`).

Live address: https://sorijigi.vercel.app (the old address, https://music-rights-agent.vercel.app,
stays as an alias)

## CORS

The browser sends the request from the Vercel origin to Railway, so the backend must allow it:

- `CORS_ORIGINS` holds both exact origins, comma-separated:
  `https://sorijigi.vercel.app,https://music-rights-agent.vercel.app`. No path, no trailing slash;
  the alias needs its own entry because the origin is matched exactly.
- No wildcard: the app answers with credentials allowed, and the list is matched exactly.
  **Preview deployments of Vercel have other addresses** and fail with a CORS error until their
  origin is added (the redeploy of the backend that follows is the price).
- Order for a new frontend address: set `CORS_ORIGINS` on Railway first, then deploy the frontend.

## Release

1. Local checks, run by the developer: `cd backend && uvx ruff check . && uv run pytest`, then
   `cd frontend && npm run lint && npm run build`.
2. If the backend schema changed: `npm run gen:api` with the backend running, and commit the
   result (the Vercel build has no backend to read it from, `AGENTS.md`).
3. Commit and push to `main`; wait for CI.
4. Backend first: `cd backend && railway up`, then `/health`. Backend changes should be additive
   (new optional fields), because for a few minutes the old frontend talks to the new backend.
5. Frontend: `cd frontend && npx vercel@latest --prod`.
6. Smoke test on the live address: enter the access code, start one run with a short case, and
   open the report.

A deploy restarts the container: a run that is streaming at that moment loses its stream, and
the service is briefly unreachable (a volume can be mounted by one instance only, so the old and
the new container do not overlap). Its checkpoints stay on the volume (`resume.md`). Do not
release while somebody is running a case.

## Rollback

- **Backend:** Railway dashboard, service, Deployments: redeploy (roll back to) the last
  deployment that was good. Without that option: check out the last good commit and `railway up`
  again. A rollback changes the image, not the volume: the data on `/app/data` stays as it is,
  so a release that changed the stored format cannot be undone by a rollback alone.
- **Frontend:** `npx vercel@latest rollback` (or the dashboard, Deployments, "Instant Rollback")
  points the production address to an earlier deployment. A rolled-back frontend keeps the
  `NEXT_PUBLIC_API_URL` it was built with.
- Roll back the two parts together when a schema changed; a new frontend against an old backend
  (or the other way round) fails on the field that is missing.

## Failure cases

| Symptom | Likely cause | What to do |
|---|---|---|
| Browser console: "blocked by CORS policy", the page shows a network error | `CORS_ORIGINS` does not contain the exact origin (preview address, `http` vs `https`, trailing slash) | Fix the variable, wait for the redeploy |
| The page throws "NEXT_PUBLIC_API_URL is not set" | Variable missing at build time | Set it, deploy the frontend again |
| 401 and the access gate asks for the code again | Wrong code, or `ACCESS_CODE` was changed | Enter the current code |
| The deployment does not start, the log says "ACCESS_CODE is empty" or "too short" | `ACCESS_CODE` missing or under 12 characters | Set a longer code and redeploy (with the single volume the service is down until it starts) |
| 429 "Rate limit exceeded" on every request of one user, even `GET` | More than `RATE_LIMIT_API` requests per minute from one IP (many users behind one NAT, or a script) | Wait a minute, or raise `RATE_LIMIT_API` |
| 429 "Rate limit exceeded" for everybody after a few runs | uvicorn does not see the client IP, so all visitors share one counter | Check that `--proxy-headers` and `FORWARDED_ALLOW_IPS` are in effect (see Limits) |
| 429 although a user has run little | `DAILY_BUDGET_USD` of the day (UTC) is used up | Wait for the next UTC day or raise the cap |
| Deployment crashes at start, logs end in the ingest step | `OPENROUTER_API_KEY` missing or wrong while the index is built | Set the key, redeploy |
| Railway reports the deployment as failed, the logs show a normal start | The health check gave up before the index build was finished | Raise the healthcheck timeout in the service settings |
| After a deploy, old runs and paused reviews are gone (404) | No volume on `/app/data`, or the mount path is different | Add or correct the volume, runs created before are lost |
| `/health` fine, but runs end in an error state | Provider outage, key without credit, or a model id that OpenRouter does not know | Look at `railway logs` and the OpenRouter dashboard |
| Build fails at `uv sync --frozen` | `uv.lock` and `pyproject.toml` differ | Run `uv lock` locally, commit, deploy again |

## Limits

- **One instance, one volume:** SQLite (checkpoints, `runs` table) and the Chroma index sit on one
  volume, and the rate-limit counters are in memory. The service cannot be scaled to several
  instances, and a restart resets the per-IP counters (the daily budget is in the database and
  survives).
- **Downtime at every deploy** (volume, see Release). No blue-green switch.
- **No backup of the volume** is set up. Losing it loses the stored runs; the index is rebuilt
  from the policies at the next start.
- **The Free plan is small and its terms change:** memory, CPU, volume size and monthly credit were
  not measured for this app and not copied here; read the current Railway plan page before
  relying on it. The audio feature does not fit (see above).
- **The client IP depends on the proxy header.** The rate limit works only if Railway's proxy
  sets `X-Forwarded-For` and uvicorn trusts it (`FORWARDED_ALLOW_IPS`, default `*`, safe only
  where nothing but the proxy can reach the port). A check after the first deploy: send requests
  from two different networks and look at the 429 counts, or log `request.client.host`.
- **Manual deploy:** a mistake in the order (frontend before backend, a dirty tree) is possible;
  nothing enforces the release list.
- **No staging:** the first test of a release is on the live service; preview deployments of
  Vercel need their own CORS entry and talk to the same live backend.
- **Not tested here:** this file describes the setup as designed in P9.1-P9.3; the rollback steps
  and the failure table are not a record of incidents.
