# Audio check: job API and worker interface (step 5, local)

Status: built and run locally (16 December 2026). The Modal half of step 5 (`ModalWorker`, the
Server app) is built and tested against a fake Server, not yet deployed to Modal
([deploy_plan.md](deploy_plan.md)); this page is the contract both workers meet. Plan: [audio_check_plan.md](audio_check_plan.md), sections 3.4
and 3.5. The measured numbers behind the bands are in
[audio_landmark_spike.md](../evaluation/audio_landmark_spike.md) (B),
[audio_acoustid.md](../evaluation/audio_acoustid.md) (A) and
[audio_eval.md](../evaluation/audio_eval.md) (G).

## Switching it on

```bash
cd backend && scripts/setup_audio.sh      # every audio extra, basic-pitch, fpcalc check
# .env:  AUDIO_MODE=check   AUDIO_NONCOMMERCIAL=true   ACOUSTID_API_KEY=...   (A needs the last two)
```

`AUDIO_MODE=check` replaces `full` and `light` (one mode at a time). `/health` reports it and
the frontend shows the check card only then. `scripts/setup_audio.sh --check` only verifies.
`uv sync` removes `basic-pitch` (it needs TensorFlow, so it is not in the lock file); the script
installs it again after the sync.

## API

| Call | Answer |
|---|---|
| `POST /runs/{run_id}/audio-jobs` (multipart `file`) | **202** with the job (`queued`), nothing is analysed yet |
| `GET /runs/{run_id}/audio-jobs/{job_id}` | the job with the stage results so far; the client polls (1.5 s) |
| `GET /runs/{run_id}` | carries the latest job as `audio_check`, so a reload shows the stored result |

Errors (the body has `detail` and, for audio, `code`): 404 `audio_disabled` (other mode),
`unknown run`, `unknown job` (also when the job belongs to another run); 409 `run_finished`,
`audio_already_analysed` (one job per run while it is queued, running or done; a **failed** job
can be followed by another); 413, 415, 422 as for the other audio modes (size, format, length);
429 (10 per hour per user, `RATE_LIMIT_AUDIO`); 503 `audio_busy` with `Retry-After: 60` (one job
runs, two wait, no more) and 503 `audio_unavailable` (the `audio` extra is not installed).

**Owner-scoped.** Both job routes need the login, like every route of a run: the run must be the
signed-in user's, else the answer is 404 `unknown run`, the same as for a run that does not exist
(`api/owner.py`; a job is its run's, so a job id alone reveals nothing). The upload limit is per user.

**Language.** The card's texts are the frontend's (`messages/<locale>/audio.json`, `audio.check`),
in en, de and ko. The job's `note` and `error` are fixed English sentences that the card does not
show: it has its own translation of the note, and says "the audio check failed" without the
server's words. A stage's `reason` is an operator message in English (it can name a command or a
setting); the card shows it behind a translated sentence ("Not available. Message of the server:
...", as for other server details, `docs/design/i18n.md`). The detector's `rates.evaluation` is
likewise replaced by a translated sentence on the card (the numbers come from the job), so a change
of what was measured (`DETECTOR_RATES` in `audio/constants.py`) needs its message changed too.

**Polling, not a stream.** A job takes 5 to 20 s here and minutes later; a poll every 1.5 s is
cheap, needs no open connection through Railway and survives a reload. The stage results arrive one
by one, so the card fills while the job runs. Server-sent events stay possible without a change of
the result shape.

## The job

`AudioJob`: `job_id`, `run_id`, `status` (`queued | running | done | failed`), `created_at`,
`finished_at`, `expected_stages` (e.g. `["A", "B", "F", "G", "D", "C"]`: A is absent without
the non-commercial flag and key, F without the flag and `AUDIO_DETECTOR`, D without the flag and
`AUDIO_COVER`, C without the flag or, with `AUDIO_STEMS=auto` (the default), where the split
would run on the CPU: it takes about a minute there and 10 to 15 s on a GPU,
`docs/evaluation/audio_device.md`; `AUDIO_STEMS=on|off` decides regardless. The worker decides
once, when it is made. The card shows a stage only if it is expected, so with F off there is no
detector section at all),
`stages`, `error` (a fixed sentence, never an exception text) and `note` (hints, not evidence, not legal advice; a stage that finds nothing does not show that a track is
original). A validator checks that a stage appears once, is expected, and that a failed job says
why.

**One result shape per stage** (a discriminated union on `stage`, `extra="forbid"`). The plan
sketched `{stage, status, data, ...}`; the data fields are flat instead, so the generated types
and the card need no cast:

| Stage | Own fields | Source shown |
|---|---|---|
| `A` AcoustID | `recordings`: `recording_id`, `title`, `artist`, `score`, `band`, `url` (MusicBrainz) | "AcoustID database" |
| `A2` recognition service (off by default) | `recordings`: `title`, `artist`, `album`, `release_date`, `label`, `url` (the service's song link), `timecode` (in the recording), `excerpt_start_s`/`excerpt_end_s`; no score and **no band**; `excerpts` (paid requests made) | "AudD music database", "AudD standard endpoint" ([audio_recognition_apis.md](../evaluation/audio_recognition_apis.md)) |
| `B` landmark | `hints`: `reference` (title, artist, license, url), `score`, `band`, `query_start_s`/`query_end_s`, `reference_start_s`/`reference_end_s`, `offset_s`; `query_seconds` | "5825 tracks", audfprint revision, density |
| `F` detector (SONICS) | `score`, `flagged`, `threshold`, `window_start_s`/`window_end_s`/`track_seconds` (the one stretch it scored), `rates` (the measured error rates: human tracks flagged, Suno tracks flagged, upper and lower 95 % bounds, what was measured), **`owner_only: true`**; no band | "sonics-spectttra-alpha-120s@094b32a" |
| `C` stems (Demucs) | `stems`: one entry per stem (`vocals`, `instrumental`) with `landmark` hints (as B) and `style` (as G); `query_seconds`: what was split (the first 120 s) | "stems against full-mix references", `htdemucs@cbc8a9b` |
| `D` cover (Essentia) | `hints`: `reference`, `score` (the z the band is judged on), `band`, `harmony` (D's z), `melody` (E's z, only where it ran); `query_seconds` (the first 90 s), `melody_used` | "496 tracks", "essentia 2.1b6 HPCP + ChromaCrossSimilarity + CoverSongSimilarity" |
| `G` style (CLAP) | `similarity`: the existing `AudioSimilarity` (hits with score and band; `collection` says which set: `audio_style`, the 5,825 tracks of the landmark index, has **no bands**, `band` is null: [audio_style.md](../evaluation/audio_style.md)) | "5825 references" (or full mode's 28 when `data/audio_style` is missing), model revision |

Every stage also has `status` (`done | unavailable | failed`), `seconds`, `reason` (required unless
`done`; then no hints), `model_revision` and `reference_set`. **Unavailable** means "could not
run here" (no index, switched off, extra missing); **failed** means it broke or timed out
(300 s). One stage failing does not stop the others. A job is `done` when every stage has
answered, even if some are unavailable or failed.

## Stage F and owner-only

F is the SONICS detector ([audio_detector.md](../evaluation/audio_detector.md)): a flag and its
measured error rates, not a band (the numbers are the held-out run's, in `audio/constants.py`:
`DETECTOR_THRESHOLD`, `DETECTOR_RATES`). It is `noncommercial` (`AUDIO_NONCOMMERCIAL`) **and off by default behind its own switch
`AUDIO_DETECTOR`** (it missed 98 % of the Suno tracks measured)
and marked **`owner_only`** (decision 4 of the plan: only the person who owns the run sees it).
Both job routes and the run view are owner-scoped ("Owner-scoped" above), so only the run's owner ever reads
a job and every read passes `owner=True`. `check_bands.banded_job(job, settings, owner=False)` is
the single place that drops the stage (and removes `F` from `expected_stages`) for any other viewer
(a reviewer, a shared page); a test pins that behaviour. **No route shows a job to anyone but the
owner today**, so nothing needs to call it with `owner=False` yet.

F and C run on `AUDIO_DEVICE` (`auto`: CUDA, else MPS if its probe passes, else the CPU; MPS aborts
the process on some macOS versions, so it is probed in a child process). Measured per track:
[audio_device.md](../evaluation/audio_device.md).

## Bands

The worker returns raw scores; the **backend computes the bands on every read**
(`audio/check_bands.py`), so changing a limit changes old results and a worker cannot invent a
band. The model holds `band: null` until then.

- **B:** the limit depends on the length of the upload because longer queries collect more chance
  matches (held-out run on the production index of 5,825 tracks, 1 % of negatives): under 20 s: 5
  (the matcher's floor), under 60 s: 11, longer: 30. `low` below the limit, `high` at twice the
  limit, `medium` between. (`LANDMARK_LIMITS` in `audio/constants.py`; measured in
  [audio_landmark_index.md](../evaluation/audio_landmark_index.md) section 6.)
- **A:** `high` from 0.90, `medium` from 0.80, else `low` (`ACOUSTID_HIGH`, `ACOUSTID_MIN_SCORE`).
- **G:** against `data/audio_style` (5,825 references) **no bands** (`band` null; the AUC is 0.69,
  bar G asks for 0.90); against full mode's 28 references `AUDIO_BAND_HIGH` and `AUDIO_BAND_LOW`.
- **C:** the same limits as B and G, per stem, with the length that was split. They were measured
  for **full mixes**; a stem has fewer peaks, so they are strict for it (see
  [audio_stems.md](../evaluation/audio_stems.md)). The card says so.

Wording on the card: `low` is "weak, could be chance"; nothing found is never "original".

## The worker interface

```python
class AudioWorker(Protocol):
    stages: list[str]                                    # what it will answer, in order
    def check(self, data: bytes) -> AsyncIterator[StageResult]: ...
```

`LocalWorker` (in `audio/worker.py`) runs A, B and G one after the other in threads, each with a
timeout, and turns an exception or timeout into a `failed` stage (only the exception type is
kept, never its message: it could hold a key or a path). **A Modal worker implements the same
Protocol** and is passed to `create_app(settings, audio_worker=...)`; the backend, the job
storage, the bands, the API and the card do not change. It must:

- keep no audio (the Modal Server/Endpoint of [audio_licences.md](audio_licences.md), section 4);
- return raw scores and stage results as above, and the reference descriptions (title, artist,
  license, url) with every hint, so the backend needs no reference data;
- answer within the timeout and never raise out of `check`.

`AUDIO_WORKER=local|modal` chooses (`audio/worker_factory.py`; `local` is the default). `ModalWorker`
(`audio/modal_worker.py`) posts the upload to a Modal **Server** (`modal_audio/server.py`, whose app
is `audio/remote_server.py`) and reads one `StageResult` per line (NDJSON) back. It retries a Server
that is still starting (503/429, until `MODAL_COLD_START_S`), never retries a stream that has begun,
and turns every failure into `failed` stages with a fixed sentence (no exception text, no header).
A stage the Server does not answer is `unavailable`. `MODAL_AUDIO_STAGES` must list what the Server
is deployed to run: the backend needs the list before the job starts. Cost, setup and what was not
verified: [deploy_plan.md](deploy_plan.md).

## Where things live

- The job is one JSON row in `audio_jobs` (the same SQLite file as the runs, `storage/audio_jobs.py`).
  Jobs still queued or running at start-up are marked failed ("The server stopped ...").
- **The audio is never stored**: the upload lives in memory for the length of the task. Stage A
  writes it to a temporary folder because `fpcalc` needs a file; the folder is removed afterwards.
  A fingerprint and the duration (not the audio) go to AcoustID. Stage A2, when it is on, sends
  three 12 s excerpts of the audio to AudD (in memory, over HTTPS); `GET /health` then answers
  `audio_excerpts_sent: true` and the upload form says so.
- The landmark index folder is self-contained (arrays, `index.json`, `references.json` with title,
  artist, license and url per track): `scripts/landmark_index.py build` or `references`.
  Without it stage B is `unavailable` and says how to build it.
- One job runs at a time (`state.audio_lock`); this machine has 8 GB of RAM and CLAP, the
  landmark index (about 400 MB) and `fpcalc` are loaded together.

## Privacy and wording

Locally the audio stays on the machine, except for the fingerprint sent to AcoustID (and, with
stage A2 on, three 12 s excerpts sent to AudD; the form's notice changes with it). When a Modal
worker is used, the notice of the upload card and `security.md` must say that the audio is sent
to a processor and not stored (decision 3 of the plan); this page does not change it.

## Tests

`tests/audio/test_audio_check_model.py` (schemas, bands, local worker), `test_audio_stages_local.py`
(B with a small real index of synthetic songs, A with a fake lookup), `tests/api/test_audio_jobs.py`
(the whole API with a fake worker: modes, errors, queue, one job per run, run view, audio not
stored; its helpers are in `audio_job_helpers.py`), `test_audio_jobs_detector.py` (stage F),
`tests/audio/test_audio_stage_detector.py`, `test_audio_detector.py`, `test_audio_stage_stems.py`
(stages F and C with fakes), `tests/test_audio_jobs_storage.py`, `tests/test_setup_audio_script.py`;
`frontend/e2e/audio-check.spec.ts` (upload, polling, hints with offsets and bands, reload, failed
job and retry, busy server, no overflow on 390 px, stage F shown and absent, stage C with a
reference found in the instrumental). **Checked by hand against the real backend
(16 December 2026):** a 30 s excerpt of a collection track was found at the right place in the
reference (score 205, `high`, 0.15 s); a full job of a synthetic remix ran A, B and G in about
7 s (G 13 s the first time, while the model loads); a track outside the collection found
nothing in B, as it should.

## Not done

A deploy of the Modal worker (built, tested only against a fake Server); a per-day budget instead of the per-IP limit;
a seek from a hint into the player (the player only has the file in light mode); SSE. (The track
form takes the audio in check mode since 20 December 2026: it starts the job once the run exists;
a refused upload waits in the run page's card with its file.)
