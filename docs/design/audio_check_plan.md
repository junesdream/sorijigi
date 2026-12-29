# Part 2: audio check (plan)

Status: **plan, build started.** Written 16 December 2026 on `feat/retrieval-experiment` with
no code and no download; the build then began on `feat/audio-check` the same day with step 1
(licence reading: [audio_licences.md](audio_licences.md)) and the data half of step 0 (the
evaluation set: [audio_eval_set.md](audio_eval_set.md)). The decisions of the developer, and the
ones taken on their behalf, are in section 7. No model was run: retrieval experiments were using
the Mac, so every stage is still unmeasured.

Tags: `[M]` measured in this repo (CLAP only), `[R]` read from the source itself on 16 December
2026 (LICENSE files, cards, terms pages), `[W]` seen only in a web search result, `[E]` an
**estimate from memory** that the first spike must replace. A plan that quotes an `[E]` number
as fact would be wrong; read them as ranges to test.

Part 1 is the compliance check (policies, licenses, a form; the audio is not analysed). Part 2
looks at the **audio itself**: is it a copy of something, does it sound like something, is it
made by an AI generator. It extends today's optional `AUDIO_MODE=full` (CLAP style hint against
28 references, [audio_eval.md](../evaluation/audio_eval.md)).

## 1. Summary

| # | Stage | Question it answers | Library | Commercial use? | GPU? | Ships when |
|---|---|---|---|---|---|---|
| A | AcoustID | Is this a *released* recording? | Chromaprint (`fpcalc`) + web service | service: non-commercial only `[R]` | no | flag (`noncommercial`) |
| B | Landmark fingerprint | Is part of this a copy of a reference (even short, noisy, cut)? | audfprint (or dejavu) | MIT both `[R]` | no | held-out bar met |
| C | Demucs stems | Feeds vocals / instrumental to B, D, E, G | Demucs (`htdemucs`) | code MIT, weights unclear `[R]` | yes (CPU possible) | per-stage gain shown; flag |
| D | Essentia cover / melody | Same song, other recording or arrangement? | Essentia | **AGPLv3** (framed non-commercial), models NC `[R]` | no | held-out bar; flag |
| E | Basic Pitch | What is the melody (notes) of the vocals? | basic-pitch | Apache-2.0 `[R]` | no | feeds D, own bar |
| F | SONICS | Does it look like Suno/Udio output? | SONICS SpecTTTra | code, weights MIT; dataset NC `[R]` | optional | bar; flag; owner-only |
| G | CLAP (exists) | Does it sound like the same style? | CLAP htsat-unfused | Apache-2.0 `[M]` | no | already live (local) |

Order of the build is in section 6. The short version: **evaluation set first, then B, A, F,
C, E, D, UI last** (the `flag` entries are the licence classes of
[audio_licences.md](audio_licences.md), section 2), each stage behind a bar that is written down before its first held-out run.

## 2. Principles (unchanged from Part 1 and the audio package)

- **A hint, never a verdict.** No stage changes a Part 1 verdict or monetization label. Audio
  results are shown next to the report with the stage's own wording ("very close to X", "the
  detector flags"). `AUDIO_NOTE`-style text on every card: not evidence of copying, not legal
  advice.
- **A match against a CC-licensed collection says "close to this CC track", never "safe".** The
  collection cannot contain the music most people would copy. State it on every "no match" card
  (the `low` band wording of `audio_eval.md` already does).
- **No audio is stored.** Only the stage results are (as `runs.audio_json` does today). The
  upload is handled in memory (`api/uploads.py`, `validate_upload`).
- **Each stage fails alone.** A stage returns `ok`, `no_result`, `unavailable` or `error` and the
  rest still show; the same way a platform check fails alone in Part 1.
- **Bars before runs.** Same discipline as the retrieval plan: held-out set frozen, bar written
  down, one run, numbers reported with intervals, misses are not tuned away.
- **Library before custom code** (AGENTS.md). Where a library has a licence problem the plan names
  the fallback instead of writing a new algorithm.

## 3. Shared parts

### 3.1 How the stages connect

```
upload (WAV/FLAC/MP3 <= 20 MB, 10-600 s)  -> validate (exists) -> decode once, keep mono 44.1 kHz
   |-- A  AcoustID         full mix (first 120 s)
   |-- B  landmark         full mix; + instrumental stem; + vocals stem
   |-- G  CLAP style       full mix                       (exists, see audio/embed.py)
   |-- F  SONICS           full mix (stems only as an experiment, see 4.F)
   '-- C  Demucs -> vocals.wav + instrumental.wav
          |-- B  (variants above)
          |-- E  Basic Pitch on vocals  -> note sequence -> melody contour
          '-- D  Essentia chroma/HPCP on instrumental and on full mix -> cover score
D and E compare against a **shortlist** (top-N from B and G), never against the whole collection.
```

What "vocals/instrumental through the other stages" means, stage by stage:

| Stage | Full mix | Vocals stem | Instrumental stem | Why |
|---|---|---|---|---|
| A AcoustID | yes | no | no | it identifies released *mixes* only |
| B landmark | yes | no | **yes** | a reused instrumental under new vocals still matches the reference's peaks |
| D cover | yes | no | **yes** | harmony/chroma lives in the instrumental; vocals add noise |
| E melody | no | **yes** | no | the tune is mostly the vocal line |
| F SONICS | **yes** | experiment | experiment | trained on full mixes; stems look "artificial" (4.F) |
| G CLAP | yes | optional | optional | style of the beat vs the voice, only if it adds something |

A stem query is compared with **full-mix references** (the peaks of a stem are a subset of the
mix's peaks). References get their own stems only if an evaluation shows the need (offline cost in
section 5).

### 3.2 Reference data (the weak point)

Today: **28** FMA tracks (CC0 / CC-BY, each license page checked by hand), 15 held-out,
`manifest.json` + `embeddings.npy` + `mean.npy`, one Chroma collection. Every number in
`audio_eval.md` comes from this size. Two consequences for any plan:

1. **Scores do not carry over.** With 100x more references the best non-match gets closer
   (more chances to be near). The bands (0.53 / 0.88) and every bar must be **measured again at
   each size** (28 -> 1k -> 10k -> 100k); they are settings, not constants.
2. **Hand-verifying every license page does not scale.** At 10k+ the rule has to become: the
   dataset's per-track license label is trusted, a random sample (for example 200) is checked by
   hand and the error rate is written down.

Sources for "far more than 28", all with per-track licenses, and what each is good for:

| Source | Size / licence | Good for | Not good for |
|---|---|---|---|
| FMA commercial-only pack (already used) | 13 shards, 10.5 GB, 16 kHz, CC-BY/CC0/PD labels; **8,802 tracks in all** (about 680 per shard) `[R]`, by few artists (158 in three shards): the shards are clustered by artist | B, G, F (human negatives), same-genre negatives | 16 kHz band-limits the audio (fine for B and E, check for F); **artists, not tracks, are the scarce thing** |
| ccMixter | per upload, many CC-BY; NC filterable; API links each remix to its sources `[R]` | **remixes and samples with known parents** (ground truth for D/E), a cappella + instrumentals | size (thousands) |
| Musopen / IMSLP-style recordings | PD / CC0 | **covers of the same work** (many recordings of one composition) | pop/electronic styles |
| MTG-Jamendo | CC, but sampled tracks mostly NC | not for the reference set | commercial use |
| SONICS dataset | 97,164 songs, 49,074 Suno/Udio `[W]`; **CC BY-NC 4.0, research only** `[R]`, 32.6 GB | nothing: **not used** (NC; the real side is from YouTube) | everything commercial |
| Da-TACOS, SHS100K, Covers80 | cover benchmarks; Da-TACOS is features only, SHS100K links to YouTube, Covers80 is commercial audio | testing D as an algorithm | shipping, committing, redistributing |

Replacing the SONICS rows, the AI side of the set is the CC BY Suno dataset described in
[audio_eval_set.md](audio_eval_set.md). Rules that follow: audio from commercial catalogues (Covers80, YouTube links) is used **locally
for evaluation only**, git-ignored like `data/audio_refs/_cache`, never committed; only ids and
hashes are in the repo. The manifest keeps today's allowed licenses (CC0, PD, CC-BY; no NC, ND,
SA) unless the developer decides otherwise. Reference *derivatives* we keep (fingerprints,
embeddings, chroma sequences, optional stems) are derived data of CC-BY works and carry the
attribution in the manifest; no reference audio is ever shown or served.

A **really large licensed catalogue** (the music people actually upload covers of) exists only
from fingerprint vendors (ACRCloud, Audible Magic class) as a paid service. That is a business
decision, outside this plan; stage A (AcoustID, community database of released recordings) is the
only stage that reaches released commercial music, and only by identity.

### 3.3 Evaluation (one frame for all stages)

Built in build step 0 (result: [audio_eval_set.md](audio_eval_set.md)) and **frozen before any
stage is judged** (SHA-256 of the files, like
`evals/freeze.py` in the retrieval experiment). Extends `evals/audio_eval.py`.

- **Splits by artist, not by track.** Reference set, dev set (to choose parameters and
  thresholds) and **held-out set** (touched once per stage) share no artist. Tracks of one album
  stay together (the repo's existing "copies of one reference stay together" rule).
- **Positives, reported separately, never pooled:**
  1. exact copy re-encoded (MP3 128 / 64 kbps, 16 kHz, mono);
  2. altered copy: the existing five transforms plus **stronger ones** the old eval did not have
     (pitch shift without tempo change, time stretch, reverb, 4 kHz low-pass, noise at 10 dB,
     speed beyond 5 %, 5-10 s excerpts);
  3. **different master / different recording of the same file family** where available (not the
     same decoded 16 kHz MP3 that the reference vector came from; the old eval's own caveat);
  4. **cover** (same composition, another performance): Musopen-style works, Covers80 locally;
  5. **remix / sample / stem reuse**: ccMixter parent-child pairs, plus synthetic mixes (a
     reference instrumental under other vocals, a 10 s sample in a new song);
  6. **mixed with other music** (reference at -6 / -12 dB under another track).
- **Negatives, reported separately:** random tracks; **same-genre, same-tempo/key tracks**;
  same-artist other albums; tracks by the same producer-style (hard negatives chosen by the
  model's own similarity are allowed but reported as a separate row, as in `audio_eval.md`).
- **Metrics per stage and per class:** top-1 identification, AUC, and the one that matters for a
  warning shown to a creator: **true-positive rate at a fixed false-alarm rate (1 % and 0.1 %)**
  on same-genre negatives, with bootstrap 95 % intervals over **artists** (not tracks). The old
  eval gave no intervals and said so.
- **Bars** are proposed per stage in section 4 and **must be fixed in the freeze commit**. They
  are proposals; the developer sets them.
- **Scale ladder:** the same eval at 28, about 1k (the set of step 0) and the whole commercial
  pack (8,802 tracks, step 2). 10k and 100k need a source with per-track licences that the plan
  has not found. A stage that works at 28 and falls apart at the top rung is reported as such, not
  shipped.
- **Compute, not only accuracy:** per run record seconds, peak RSS (`ru_maxrss` in a subprocess,
  as `spike_clap.py` did), and on Modal the billed seconds.

### 3.4 API and UI (shared)

Today: `POST /runs/{id}/audio` is synchronous, one analysis at a time (`audio_lock`), 10 per
hour per IP, one `runs.audio_json` result. Part 2 takes minutes, not a second, so:

- **Jobs.** `POST /runs/{id}/audio-check` returns a job id; the client follows progress with the
  streaming channel the run page already uses (`@microsoft/fetch-event-source`), or polls.
  **Built: polling** (`POST /runs/{id}/audio-jobs`, `GET .../{job_id}`; the stage shape is flat
  per stage, not `data`). The
  result is a list of stage results with the shape
  `{stage, status, data, seconds, model_revision, reference_set_version}`; `extra="forbid"` as
  everywhere. Stages run in the worker concurrently where independent (A, B, G, F), then C
  and what depends on it.
- **Storage.** `audio_json` holds one hint today; Part 2 needs the list (a migration or a second
  column/table; decision for the build, not here). Bands/labels are computed on read from
  settings, as `audio/bands.py` does.
- **Mode.** `AUDIO_MODE` is `off | light | full | check`. **Built (step 5): `check` is the job API
  with the local worker**; a remote worker will be a different `AudioWorker`, not a new mode
  (see [audio_job_api.md](audio_job_api.md)). `/health` reports it, the frontend already shows only what it allows.
- **UI.** One "Audio check" section in the report with a card per stage, neutral colours (no
  red/green), each card: one sentence, the evidence (reference title, artist, license link; for B
  the matching time ranges in your track and in the reference, which the existing
  `audio-player.tsx` can seek to), the stage's limit sentence, and a "not available / not run"
  state. Stage F is the one card where wording is critical (4.F). The uploaded audio is not
  kept: after a reload the player is empty, as today.
- **Privacy text changes.** Part 2 sends the audio to a third-party worker (Modal), and stage A
  sends a fingerprint and the duration to AcoustID. `docs/design/security.md` and the upload card
  must say so before the first upload, and the access-code/consent rule applies to it. Modal's
  retention is read (audio_licences.md, section 4) and the design above follows from it.
- **Rate and size limits** stay (20 MB, 10-600 s); a per-IP limit becomes a per-day budget
  because a check now costs money.

### 3.5 Modal as the worker

The backend stays on Railway (Free plan, no GPU, 2 GB RAM is already too small for CLAP, per
`deployment.md`). Part 2 runs as a **separate Modal app** that the backend calls over HTTPS with a
shared secret.

- **CPU class** (B, A, E, D, G, F): 2 cores, 4-8 GiB; weights and reference indexes on a Modal
  Volume, loaded once per container start; scale to zero when idle.
- **GPU class** (C, optionally F): a T4 or L4; same Volume; scale to zero.
- **No audio retention (decided):** Modal keeps the inputs and outputs of *Functions* up to 7
  days, but *Servers/Endpoints* have zero data retention `[R]`. So the backend streams the
  upload to a Modal **Server** and relays progress and result as events; no function is
  `.spawn`ed with the audio as an argument, and nothing logs payloads. Details:
  [audio_licences.md](audio_licences.md), section 4.
- Rates read from modal.com/pricing on 16 December 2026 `[R]` (they equal the third-party
  captures the first version used): T4 $0.000150/s ($0.54/h), L4 $0.000206/s ($0.74/h), A10
  $0.000275/s ($0.99/h); CPU $0.0000131 per core-second, where **a core is a physical core, 2
  vCPU** ($0.047 per core-hour); memory $0.00000222 per GiB-second ($0.008 per GiB-hour);
  Volumes $0.09 per GiB-month; network egress $0.04 per GiB. The Starter plan is $0 plus
  compute with **$30 of free compute per month**. GPU containers also pay for their CPU and
  memory (assumed `[E]`). The page does not date the repricing.
- Cost per track is in section 5; the cold start (container start plus model load, seconds to
  tens of seconds `[E]`) is the main user-visible delay and the reason for a progress display.
- Local development stays on the developer's Mac (Apple M1, 8 GB). **MPS** is the Apple GPU
  backend of PyTorch; Modal has none, so MPS timings are for the developer's loop only and
  Modal timings (CPU/T4) are the ones that count. 8 GB RAM is tight for Demucs (4.C).

## 4. Stages

Tags: `[M]` measured in this repo, `[W]` web, 16 Dec 2026, `[E]` estimate/memory, **verify**.
Time and RAM are for one track of about 4 minutes unless stated.

### A. AcoustID (Chromaprint)

- **Does:** fingerprints the first 120 s with Chromaprint and asks the AcoustID database whether
  that recording was submitted (MusicBrainz recording id, title, artist). Catches "this is a
  released track" (an upload that is somebody's song); says nothing about unreleased AI tracks,
  covers, or samples.
- **Library and licence `[R]`:** Chromaprint / `fpcalc` (own code MIT, with FFmpeg parts LGPL
  2.1, so LGPL 2.1 as a whole; run it as a separate binary), Python binding `pyacoustid` (MIT).
  The **web service: "No commercial usage ... free for non-commercial use only", to use it
  commercially "sign up"** (price not published); about 3 requests/s; needs an application API
  key. **Class `noncommercial`: behind the flag until a commercial plan exists.**
- **RAM / time:** under 50 MB; fingerprint under 1 s plus 0.2-1 s for the lookup `[E]`. Same on
  MPS and CPU (no model).
- **Reference data:** none of ours; the community database (size not checked). Coverage is
  strongest for mainstream releases, weak for independent and **recent AI-generated** releases.
  A hit gives metadata, not a license.
- **Evaluation:** a small separate set: 50-100 released tracks (local, from the developer's own
  library, never committed) as exact copy, MP3 64 kbps, 30 s cut, plus same-genre unreleased
  tracks (negatives, expect no hit) and FMA tracks (partly in MusicBrainz). Metrics: hit rate per
  class, wrong-recording rate (a hit that is a different recording: must be 0), lookup failures.
  Bar (proposal): exact and re-encoded copies >= 90 % found; wrong-recording hits 0 in the held-out
  negatives. Cover/remix classes reported but **not expected to pass**.
- **API/UI:** one card: "Matches a released recording: <title - artist> (MusicBrainz link)" or
  "No match in the AcoustID database. This does not mean the track is original." Privacy line:
  a fingerprint (not audio) is sent.
- **Modal fit and cost:** the cheapest stage (about 1-2 s of CPU, $0.00005 `[E]`). It can also run
  on Railway (needs the `fpcalc` binary and outbound network), so it does **not** need Modal;
  keep it in the worker only for one code path.
- **Risk:** terms and a third party; the stage can be dropped without touching the others.
- **Built and measured (16 December 2026):** `audio/acoustid_lookup.py`, behind
  `AUDIO_NONCOMMERCIAL` and `ACOUSTID_API_KEY` (`audio/stages.py`), over https. On the eval set
  it finds a released recording when AcoustID knows it, through MP3, mono 16 kHz, a 4 kHz low-pass
  and 20 dB of noise (held-out: 55 of 55 known tracks for exact copies), with **0 wrong
  recordings** in 2,478 cases; EQ, reverb, pitch, tempo and mixes are not found (a mix names the
  loud partner). **Most of the set is not in the database** (46 % of held-out references, 27 % of
  negatives are), so "not found" says nothing about originality. The frozen bar names a local set
  of released tracks that does not exist, so the bar is not judged:
  [audio_acoustid.md](../evaluation/audio_acoustid.md).

### B. Shazam-style landmark fingerprinting (Wang 2003)

- **Does:** finds spectrogram peaks, pairs them into "landmarks" (frequency of peak 1, frequency of
  peak 2, time difference), hashes them and votes for a consistent time offset between query and
  reference (A. Wang, "An Industrial-Strength Audio Search Algorithm", ISMIR 2003). It answers
  "does a stretch of this track match a stretch of reference X" with **timestamps**, survives
  noise, EQ, MP3 and short excerpts, and also reused instrumentals (peaks are kept when only the
  vocals change). It does not survive pitch or tempo changes beyond a few percent, covers, or
  re-performances. It is the stage that closes the two weaknesses `audio_eval.md` found for CLAP
  (excerpts 0.56, noise 0.53).
- **Library choice, dejavu vs audfprint:**

  | | audfprint (D. Ellis, LabROSA) | dejavu (W. Drevo) |
  |---|---|---|
  | Storage | in-memory hash table saved to a file | MySQL or PostgreSQL `[W]` |
  | Fit here | no database server; one file on a Modal Volume; fine to about 10k tracks | needs a hosted database; scales with SQL |
  | Robustness knobs | density, time-shift, "match" output with offsets and counts | fewer knobs `[E]` |
  | Maintenance | last push 2019-09-24; the Python code runs as is `[R]` | last push 2024-04-22 `[R]` |
  | Licence `[R]` | MIT (Dan Ellis, Columbia University and Google) | MIT (Will Drevo) |
  | Limits `[R]` | times alias past about 380 s unless `--maxtimebits 16`, which cuts the track ids to 65k; a fingerprint bucket holds 100 entries and drops at random when full | none read |

  **Recommendation:** spike **audfprint first** (file-based, matches our "one file per release of
  the reference set" model, gives offsets). If neither is maintained well enough at the date of the
  spike, the fallback is a small in-house implementation of the paper (peak picking, hash,
  offset histogram: a few hundred lines) after an explicit decision, because AGENTS.md prefers an
  existing library. dejavu is the choice only if the collection must live in Postgres.
  **Spike result (16 December 2026, dev partition):** audfprint, vendored, because it cannot be a
  dependency (no packaging) and runs unchanged on Python 3.12. dejavu does not install on it and
  needs SQL; its algorithm found more in 5 s excerpts and samples at 5 times the compute. Numbers:
  [audio_landmark_spike.md](../evaluation/audio_landmark_spike.md). **Held-out run (once,
  density 40, chosen by the developer): the B bars are met** (copies, EQ, noise, excerpts of 10 s
  or more 1.000; offsets within 1 s in 97.7 % of hits; synthetic cut-ups 25 of 25; synthetic
  covers 0 of 36 reported as a copy); 5 s excerpts 0.95, a reference under another track 0.73 to
  0.79, tempo and pitch changes about 0.
- **RAM / time `[M]`:** measured with the production index (496 tracks, 4.4 million hashes,
  density 40): 404 MB on disk, 400 MB in RAM, loads in 0.1 s; a query takes a median 0.03 s for a
  10 s excerpt, 0.07 s for 30 s, 0.5 s for a whole track (p95 1.1 s); building takes 0.41 s per
  track. At 1,972 tracks the whole-track median is 0.59 s (p95 2.3 s). **The table of the whole
  pack must be twice as big:** extrapolated, 8,540 tracks give 76 million hashes, of which a
  `2^20 x 100` table would drop about 25 % and a `2^21` table (800 MB) about 9 %, and thresholds
  have to be measured again there. Tracks over 761 s cannot be indexed whole (3 % of the pack).
  [audio_landmark_index.md](../evaluation/audio_landmark_index.md). MPS: not used.
- **Reference data:** the FMA commercial pack, grown on the scale ladder (1k, 10k, 100k).
  Reference audio is decoded once at build time and **not kept**, only the fingerprints and the
  manifest rows.
- **Evaluation:** classes 1, 2, 3, 5, 6 of section 3.3 (cover class is expected to fail and is
  there to prove the limit), negatives random and same-genre. Bar (proposal): **TPR >= 95 % on
  exact/re-encoded/EQ/noise-20 dB copies and excerpts >= 10 s at 0.1 % false-alarm rate on
  same-genre negatives; time offsets within 1 s of the truth.** Reported but not required: pitch
  shift, time stretch >5 %, covers.
- **API/UI:** card "Part of your track matches <reference>": the two time ranges, the number of
  matching landmarks as a strength in words (weak/strong, bands measured like CLAP's), the
  reference's license and link. Highest-value card for a human: it shows *where* to listen.
- **Modal fit and cost:** CPU class; about 5 s of billed time per track `[E]`; the index on a
  Volume, loaded at container start.
- **Risk:** index growth, stems as queries must show a gain in evaluation (section 3.1).

### C. Demucs stems (vocals / instrumental)

**Status, 17 December 2026: built and measured on a dev subset** ([audio_stems.md](../evaluation/audio_stems.md)): +4 of 32 `mixed` queries over the full mix, none lost, no false alarm in 30 negatives; about one minute of CPU per minute of audio, so only the first 120 s are split.

- **Does:** separates a mix into vocals and the rest (`htdemucs`: drums, bass, other, vocals; the
  instrumental is the sum of the three non-vocal stems). It is a **preprocessing stage**, with no
  verdict of its own.
- **Library and licence `[R]`:** Demucs, code MIT. The original repository is archived; the
  maintained one is `adefossez/demucs` (push 2026-10-26), whose README says v4.1.0 hosts the
  weights on Hugging Face. **Weights:** the README states "The license of the weights is not
  clear: MusDB contains some data that were only usable for research purpose" and that the author
  cannot clarify it; the Hugging Face card carries no licence field (the plan's earlier
  `license: mit` was wrong). **Class `noncommercial`: unresolved, behind the flag; fine for a
  non-commercial project.** Prefer the pinned revision and
  safetensors/known files only (the existing rule for CLAP weights in `audio/constants.py`
  applies: no unpinned pickle).
- **RAM / time:** the biggest stage. README-level memory (about 3 GB of GPU, about 7 GB of RAM on
  CPU for long inputs, from memory `[E]`) **does not fit the developer's 8 GB Mac comfortably**
  and not a 2 GiB container; use the segment option or the Modal GPU. Time `[E]`: on a T4 about
  15-40 s for 4 minutes; on the M1 (CPU or MPS, some operators may need the CPU fallback) one to
  several minutes; CPU on Modal minutes. **Measure first.**
- **Reference data:** none for itself. References need stems only if the evaluation shows a stem
  query against a full-mix reference is not enough (3.1); the one-off cost is in section 5.
- **Evaluation:** an ablation, not a stand-alone score: for B, D, E, G and F, the same held-out
  run **with and without** stems. Include the failure to look for: separation artefacts raising
  false alarms (human tracks flagged by F, vocal bleed matching in B). A stage uses stems only if
  its held-out number improves with a stated margin (proposal: TPR up >= 5 points at the same
  false-alarm rate, or a class that was 0 becomes measurable, such as "reused instrumental").
  Stems of a mono 16 kHz mix are worse than of 44.1 kHz stereo: report the input quality.
- **API/UI:** invisible, except an optional "listen to the separated vocals" player is
  **not recommended** (it would make the app a stem tool and store audio). Progress shows
  "Separating vocals and instrumental".
- **Modal fit and cost:** the one stage that wants the GPU class: about $0.006 per 4-minute track
  at 30 s on a T4 with 2 cores and 8 GiB `[E]` (section 5).
- **Risk:** weights licence, memory, and that every other stage's quality now depends on the
  separator.

### D. Essentia cover and melody

- **Does:** extracts harmony features (chroma / HPCP) and compares two songs with a
  cover-detection measure (Essentia's chroma cross-similarity and Smith-Waterman-style
  cover-song similarity, after Serra et al.; algorithm names to check against the installed
  version `[E]`). It answers "the same song in another recording" and, with the melody from stage
  E or Essentia's own predominant-melody algorithm (Melodia), "a similar tune". It is **pairwise**:
  cost grows with the number of references, so it only runs on the **shortlist** from B and G (top
  20-50), never on 100k tracks.
- **Library and licence `[R]`:** Essentia is **AGPLv3** ("for non-commercial applications" in the
  maker's words), or a commercial licence from the Music Technology Group. Its pretrained models
  are non-commercial: the licensing page says CC BY-NC-SA 4.0, the `models/LICENSE` file says
  NC-**ND** in its header and NC-SA in its body (inconsistent; both are NC), proprietary licence
  on request. The classical chroma/cover algorithms need no model file. **Consequence:** running
  Essentia in our service means, for AGPL, offering the worker's source to its users (accepted:
  the repo goes public later, AGPL is fine), and a paid product needs the commercial licence.
  **Class `noncommercial`, behind the flag.** **Fallback with a permissive licence:** librosa
  (ISC) chroma and cross-similarity with a DTW/Smith-Waterman step, accepting lower accuracy
  (class `clear`). Discogs-VINet is **out**: metadata CC BY-NC-SA 4.0, code AGPL, features for
  non-commercial research on request, audio from YouTube. Essentia and librosa are compared in
  the spike on the same eval, not chosen on reputation.
- **RAM / time:** feature extraction 1-3 s per track, pairwise score about 10-100 ms per pair
  `[E]`, so a shortlist of 50 is a few seconds; RAM a few hundred MB without TensorFlow `[E]`.
  Stored chroma per reference about 100 KB `[E]` (about 10 GB for 100k; store only the shortlist
  universe or a compressed form). CPU only; no MPS.
- **Reference data:** needs **several recordings of the same work** in the collection or the
  question cannot be asked: Musopen-style classical sets, ccMixter parents with their remixes,
  and local Covers80 for testing. The pop-cover case (what creators actually do with AI) has
  **no licensed reference data**; say so on the card and in `limitations.md`.
- **Evaluation:** classes 4 and 5 and the covers-vs-same-genre-negatives row (the hard one:
  harmonic progressions are shared by many songs). Bar (proposal): **TPR >= 60 % on covers at 1 %
  false alarms on same-genre negatives**, and 0 "cover" results at the high band on
  the same-genre negatives of section 3.3; otherwise the card stays off. Report separately: Essentia
  vs librosa vs Discogs-VINet.
- **API/UI:** card "Similar harmony/melody to <reference>" in bands from the measured scores,
  wording "may be a cover or built on it", never "copy". Hidden unless the evaluation passes.
- **Modal fit and cost:** CPU class, about 5-10 s of billed time per track `[E]`.
- **Risk:** the licence, and **precision**: composition similarity is where false alarms hurt
  most (blues, four-chord pop).

### E. Basic Pitch (melody)

- **Does:** transcribes the vocals stem to notes (onset, offset, pitch), from which a melody
  contour is built (transposition-invariant: intervals, not absolute pitches) for the
  comparison in D. Used alone it also gives the creator-facing facts (key, tempo range) that the
  cards can show.
- **Library and licence `[R]`:** Spotify's `basic-pitch`, Apache-2.0 (the models are in the same
  repository), class `clear`. It loads TensorFlow, CoreML, TFLite or ONNX models in that order
  `[R]`: pick ONNX or TFLite to avoid a full TensorFlow in the image (a few hundred MB; check).
- **RAM / time:** a very small model (well under 1 GB RAM, seconds per track `[E]`; CoreML on the
  Mac may use the Neural Engine, which is a local-only gain). Polyphonic/noisy input degrades;
  transcribing a **vocal stem** is its best case, a full mix is not.
- **Reference data:** a melody contour per reference, computed once offline (a few KB each);
  needs the same stems/vocals pass as the reference set if stems of references are used, or
  Basic Pitch on the full mix with weaker results (decided by the ablation).
- **Evaluation:** note transcription itself is not our claim; we evaluate the **melody match**:
  ccMixter vocal remixes/a cappellas against their parents and Musopen solo melodies against
  other performances, versus same-genre negatives. Bar (proposal): improves D's cover TPR by >= 5
  points at the same false-alarm rate, or it is dropped (D uses Essentia's Melodia instead).
- **API/UI:** no card of its own; D's card says which melody evidence was used.
- **Modal fit and cost:** CPU class, under $0.001 per track `[E]`.
- **Risk:** accuracy on sung, effects-heavy or AI vocals (artifacts, no stable pitch).

### F. SONICS (AI-generated music detection)

- **Does:** classifies a song as real or synthetic. SONICS is a dataset of 97,164 songs
  (49,074 from Suno and Udio) with SpecTTTra models, a spectro-temporal transformer that
  handles long inputs efficiently; pretrained 5 s and 120 s variants are on Hugging Face and load
  with the `sonics` package `[W]`.
- **Library and licence `[R]`:** code and weights are **MIT** (README: "MIT License for code and
  models"); the **dataset is CC BY-NC 4.0, research only**, and its real songs come from YouTube
  (not used by us). The weights were trained on that NC dataset and no text says what that means
  for them: a question for a lawyer. **Class `noncommercial`, behind the flag, and shown only to
  the run's owner (section 7, decision 4).**
- **RAM / time:** the 120 s model on a full track about 2-10 s on CPU, under 1 GB `[E]`; MPS
  works for PyTorch generally but is not tested; a GPU is not needed.
- **Reference data:** none (it is a trained classifier). For *evaluation* it needs **fresh
  Suno/Udio output** the developer generates (the app already has Suno/Udio cases) because the
  published model was trained on older generator versions; and **human tracks** of the same
  genres and production levels (FMA, plus the developer's own library locally).
- **Evaluation (the strictest in this plan):** the cost of a false positive is a real artist
  called a fake. Held-out classes: (1) fresh Suno and Udio output (several versions, several
  genres), (2) other generators if obtainable, (3) **human tracks, same genre, heavily mastered,
  electronic, lo-fi, vocals with effects** (the hard negatives), (4) the same tracks after MP3 128,
  16 kHz, and **after Demucs** (stems), (5) **partly AI** (human vocals over an AI instrumental),
  where the right answer is unclear and the stage is only reported, not scored. Metrics: AUC,
  TPR at 1 % and **0.1 %** false-positive rate on class 3, per generator and per codec. Bar
  (proposal): **FPR <= 0.5 % on class 3 with a 95 % upper bound below 2 %**, TPR >= 90 % on
  fresh Suno/Udio; the SONICS paper reports lower performance on unseen generators `[E]`, so a
  failure on newer versions is likely and is the finding, not an error.
- **Stems:** run it on the full mix by default. A separator's artefacts can look like
  generator artefacts, so the stem variants are an **experiment** with their own false-positive
  row; they ship only if they pass the same bar.
- **API/UI:** the card is worded as **"The detector flags / does not flag typical Suno or Udio
  artefacts" plus its measured error rates and "does not detect AI parts that were edited, mixed
  or from other tools"**; never "AI-generated: yes/no". Optional cross-check with Part 1's
  self-declared `ai_tool` / `ai_parts`, shown to the **human reviewer only** ("declared no AI,
  detector flags"); it never changes the verdict. Whether to show it to the creator at all is
  a decision (section 7).
- **Modal fit and cost:** CPU class is enough, about 5-10 s of billed time `[E]`; sharing the GPU
  class with C saves a second container.
- **Risk:** distribution shift (new generators), false positives on human music, a decision
  that looks like authority. The eval and the wording carry the weight here.

### G. CLAP style (already built): "style only"

- **Does:** unchanged: 512-d embedding of 10 s windows, mean, centred cosine to the references,
  three bands. After Part 2 its **role is narrowed**: it is the "sounds like" card and a
  shortlist source for D, **not an identity test** (identification is B's job).
- **Library and licence:** `laion/clap-htsat-unfused`, Apache-2.0 `[M]`, pinned revision, weights
  are a pickle so only the pinned repo is loaded. Commercial: yes.
- **RAM / time `[M]`:** about 0.4 GB resident, 0.8-0.9 GB peak; **median 0.90 s per input on the M1
  CPU, max 1.5 s**; 0.31 s per warm 30 s clip; start-up about 7 s. Linux and Modal timings not
  measured (estimate: a few times slower on 2 vCPU, still around a second per 30 s clip).
- **Reference data:** 28 references today; scale ladder like B. Embeddings are 2 KB each, so
  100k references is about 200 MB: size is not the problem, **score inflation is** (3.2). The
  bands must be re-derived at each size, and with 10k+ references the hard-negative row will
  move toward the copy range.
- **Evaluation:** the existing eval re-run on the new frame (same-genre negatives at scale, the
  stronger transforms, cover/remix classes). Expected honest outcome: identification stays high
  for altered copies, detection against same-style tracks stays weak (AUC 0.79 on hard negatives
  today `[M]`), covers low. If the bands at scale cannot be justified, the card is cut to
  "nearest style references" with no band.
- **API/UI:** the existing card (`audio-hint-card.tsx`), wording kept ("a style hint, not evidence
  of copying"), moved under B's card in the audio section.
- **Modal fit and cost:** CPU class, about 2-3 s billed per track `[E]`; this stage is also the
  only one that could keep running locally.

## 5. Cost model (all estimates; replace with measured billed seconds)

Billed-second cost uses the Modal rates in 3.5. Assumptions: CPU container 2 cores + 4 GiB
= $0.0000262 + $0.0000089 = **$0.0000351 per second**; GPU container T4 + 2 cores + 8 GiB =
$0.000150 + $0.0000262 + $0.0000178 = **$0.000194 per second**.

| Stage | Container | Busy seconds `[E]` | Cost per track |
|---|---|---|---|
| A AcoustID | CPU | 2 | $0.00007 |
| B landmark | CPU | 5 | $0.00018 |
| G CLAP | CPU | 3 | $0.00011 |
| F SONICS | CPU | 8 | $0.00028 |
| C Demucs | GPU (T4) | 30 | $0.0058 |
| E Basic Pitch | CPU | 8 | $0.00028 |
| D Essentia | CPU | 8 | $0.00028 |
| **Hot path total** | | about 65 s | **about $0.007** |
| Cold start (container + model load) | GPU and CPU | +20-40 s, paid only when scaled to zero | +$0.005-0.01 |

Rough use: 1,000 checks about $7-17; 10,000 about $70-170 (entry plan credit may cover the first
part: check). The check is **dominated by Demucs**; without C it is about $0.001 per track.

**Offline reference building** (one-off per reference-set release, on Modal):

| Work | Per track | 10k | 100k |
|---|---|---|---|
| Fingerprints (B), CLAP (G), melody contours (E), chroma (D), CPU, about 15 s | $0.0005 | $5 | $53 |
| Stems of every reference, if needed (C), T4 30 s | $0.0058 | $58 | $580 |

Downloading and decoding the FMA pack (10.5 GB) and storing the results on a Volume (storage
price not checked) are on top. These figures show that 10k references is a small cost; 100k is
still a few hundred dollars at most, so **the limit is evaluation and licence checking effort,
not compute**.

## 6. Build order

Every step ends with a frozen result, a short entry in `docs/decisions.md` and an update of
`limitations.md`; a stage that misses its bar is shipped as "experimental, off by default" or
dropped, and the miss is written down (the repo's existing practice for the two edge misses).

| Step | What | Why this order | Gate to continue |
|---|---|---|---|
| 0 | **Evaluation frame and data**: manifest v2 (artist ids, splits, classes), the transform and mix generators, the held-out freeze, bootstrap intervals, the scale ladder script; a spike script per stage in the style of `spike_clap.py` (subprocess per model, peak RSS) | everything else is judged by it; written before any stage, as in the retrieval plan | frozen set, bars signed by the developer |
| 1 | **Licence reading** (one sitting, no code): audfprint, dejavu, Basic Pitch, SONICS (code, weights, data), Demucs weights, Essentia commercial question, AcoustID commercial question | decides what may ship in a paid product and which fallback to spike | table in section 1 filled with verified licences |
| 2 | **Reference set to about 1k, then the whole commercial pack (8,802)** (FMA; labels cross-checked, section 7 decision 5); re-measure G (CLAP) at scale | all later numbers depend on the size; G's bands are probably invalid at scale | G re-banded or cut to "nearest references" |
| 3 | **B landmark** on CPU, local first (spike done, see the progress table) | highest value per effort; deterministic; explainable (timestamps); fixes the known CLAP gaps | B bar met on held-out |
| 4 | **A AcoustID** (parallel with 3, tiny) | independent; answers "released track" | behind the `noncommercial` flag; bar met |
| 5 | **Modal worker (a Server with zero data retention) with stages A, B, G and the job API/UI skeleton** | the product path exists before the heavy stages; measures cold start and real billed seconds | end-to-end upload -> 3 cards on Modal, cost per track measured |
| 6 | **F SONICS** (full mix only), then its stem variant | needs fresh Suno samples (in the set) and human hard negatives; wording and false-positive work, not engineering | F bar met, else not shown at all; owner-only either way |
| 7 | **C Demucs on the GPU class** and the **ablation** of stems for B, F, G | quality and cost are only known after 3-6; stems stay only where the ablation says so | per-stage with/without table |
| 8 | **E Basic Pitch** on the vocals stem, then **D Essentia/librosa/VINet** on the shortlist | hardest to get right, licence-bound, needs the cover/remix data; depends on 7 | D bar met at 1 % false alarms, else off |
| 9 | **UI polish and documentation**: the cards, the privacy text, `deployment.md`, `limitations.md`, `audio_eval.md` successor | last, because which cards exist depends on 3-8 | developer review |

Steps 3 and 4, and 6 and 7, can run in parallel. The developer decided to **build all seven
stages locally now** (the stages A to G of section 1), in this order, with the heavy ones
(C Demucs, F SONICS, any CLAP re-run) only when nothing else is using the Mac.

**Progress, 16 December 2026**

| Step | State |
|---|---|
| 1 licences | **done**: [audio_licences.md](audio_licences.md) (every `[E]` and `[W]` licence line of this plan is now `[R]`) |
| 0 evaluation frame | **data half done**: the set (1,425 items of which 293 **synthetic**, 496 in the collection, 5,888 cases), the bars, the freeze file and `verify` ([audio_eval_set.md](audio_eval_set.md)); the transform generators are written (`audio_set_transforms.py`). **Real classes still empty: remixes (ccMixter refuses file downloads), covers, different masters, partly-AI;** synthetic stand-ins exist for the first, the second and the last (section 4 of that file: re-played melodies, cut-ups, Suno audio mixed into human tracks; marked `_synth`, never to be called real). **Not done:** the bootstrap and scale-ladder scripts, the per-stage spike scripts |
| 3 B landmark | **built, held-out run done (once, density 40), bars met**: audfprint chosen over dejavu ([audio_landmark_spike.md](../evaluation/audio_landmark_spike.md)), vendored (`audio/vendor/audfprint/`, MIT, 3 import patches), `audio/landmark.py` (`LandmarkIndex`: add, query with time ranges, stats, save and load without pickle), `LandmarkMatch` schema, 14 tests, `evals/audio_landmark_eval.py`; **production index of the 496-track collection built and measured** (`scripts/landmark_index.py`, [audio_landmark_index.md](../evaluation/audio_landmark_index.md): 400 MB RAM, whole-track query 0.5 s). Weak: 5 s excerpts 0.95, a reference under another track 0.73 to 0.79, tempo and pitch 0. **The whole pack needs a `2^21` table and new thresholds; tracks over 761 s cannot be indexed;** no API, card or worker yet (step 5) |
| 4 A AcoustID | **built, held-out run done (once)**: `audio/acoustid_lookup.py`, `audio/stages.py` (the `noncommercial` flag, `AUDIO_NONCOMMERCIAL`, `ACOUSTID_API_KEY`), pyacoustid extra `audio-acoustid`, `fpcalc` via `brew install chromaprint`, 17 tests, `evals/audio_acoustid_eval.py` ([audio_acoustid.md](../evaluation/audio_acoustid.md)): known recordings found through MP3, low-pass and noise, **0 wrong recordings**, EQ and reverb partly, pitch, tempo and mixes not; **only 46 % of the held-out references are in the database**; the frozen bar names a set that does not exist, so it is not judged; no API or card yet (step 5) |
| 5 local half | **built, run against the real backend**: `AUDIO_MODE=check`, job API (`POST /runs/{id}/audio-jobs` -> 202, poll `GET .../{job_id}`, latest job in the run view), `AudioWorker` Protocol + `LocalWorker` (A, B, G; the seam a Modal worker will implement), backend-computed bands, `audio_jobs` table, run-page card (source, time ranges, band per stage), `scripts/setup_audio.sh` (all extras + basic-pitch), tests and Playwright e2e; details and contract: [audio_job_api.md](audio_job_api.md). **No Modal worker, no cost measurement, no privacy notice for a remote worker yet** |
| 6 F SONICS | **built, held-out run done (once)**: `audio/detector.py` (pinned revisions, SHA-256, `weights_only`), `audio/vendor/sonics/` (MIT, inference only, bit-identical to the authors' code), `audio/stage_detector.py`, stage F in `LocalWorker` and the job API (`owner_only`, `owner=False` drops it), card with the measured error rates, `evals/audio_detector_eval.py` ([audio_detector.md](../evaluation/audio_detector.md)): **false positives 2 of 688 human tracks (0.29 %, upper bound 0.91 %): bar met; format-matched Suno detection 2 of 97 (0 of 74 for v5.5 and v5), AUC 0.56: bar missed**; at original quality 41 % (confounded). CPU only: MPS aborts the process on this macOS. **Off by default behind its own switch `AUDIO_DETECTOR`** (the bar's alternative; card hidden when off), shown with its rates in the sentence when on. Redone with soxr, the production resampler: format-matched unchanged (2 of 97, AUC 0.56), original quality 27 % instead of 41 % |
| 7 C Demucs | **built, ablation on a dev subset (held-out not run)**: `audio/stems.py` (htdemucs, safetensors pinned by revision and SHA-256, CPU), `audio/stage_stems.py` (B and G per stem, first 120 s), stage C in `LocalWorker` and the job API (`noncommercial` flag), per-stem hints on the card, `evals/audio_stems_eval.py` ([audio_stems.md](../evaluation/audio_stems.md)): **on 32 `mixed` queries the full mix found 17, full mix or a stem 21 (+4, none lost), 0 of 30 separated negatives alarmed**; the point gain meets the +5 points margin, the sample does not make it firm; about 1x realtime on the CPU |
| 8 E + D | **built, dev run and one held-out run done, bars missed, off by default**: `audio/cover.py` (Essentia HPCP, `ChromaCrossSimilarity`, `CoverSongSimilarity`, z against the other references), `audio/melody.py` (Basic Pitch, melody intervals, local alignment), `audio/stage_cover.py`, stage D in `LocalWorker` and the job API (`noncommercial` flag, own switch `AUDIO_COVER`, `AUDIO_COVER_MELODY`), card hints in en, de and ko, `scripts/cover_index.py`, `evals/audio_cover_eval.py` ([audio_cover.md](../evaluation/audio_cover.md)): **on the 36 held-out synthetic covers D found 25 (69 %) at the limit fixed on dev, but with 18 of 327 negatives (5.5 %) flagged against the 1 % of the bar**; at the held-out negatives' own limit 23 of 36 at 3 false alarms (calibrated on the same negatives). E found 0 of 36 and added false alarms: dropped from the default. Real covers, the vocals stem and a shortlist are not done |
| 2, 5 (Modal half), 9 | not started |

## 7. Decisions

Asked in the first version of this plan; answered on 16 December 2026. Decisions 1 to 4 are the
developer's words (the first four rows), 5 to 7 were left to Claude ("decide yourself") and are
open to being overruled; each has the reason next to it.

| # | Question | Decision | By | What follows |
|---|---|---|---|---|
| 1 | Commercial or paid, now or later? | **Later.** The non-commercial parts stay behind a flag and are documented | developer | one setting `AUDIO_NONCOMMERCIAL` (off by default); every stage has a licence class (`clear` or `noncommercial`) in [audio_licences.md](audio_licences.md), section 2. Today `clear` = B, E, G; `noncommercial` = A, C, D (Essentia), F |
| 2 | AGPL: publish the worker's source? | **Repo private now, public later; AGPL is fine** | developer | Essentia (AGPL) is allowed in the spike and behind the flag. The AGPL source offer is met when the repo is public; until then nothing is served to outside users. librosa stays the `clear` fallback for D |
| 3 | Send audio to Modal? | **Later; no audio retention and a notice to the user** | developer | Modal **Server/Endpoint** (zero data retention) instead of `.spawn`ed Functions (inputs kept up to 7 days): plan section 3.5 and audio_licences.md, section 4. The notice (upload card, `security.md`) says that the audio is sent to a processor and not stored; wording is written with step 5 |
| 4 | Show stage F to creators? | **Only to the run's owner, as a hint with the measured error rate** | developer | the card shows the detector's answer with the false-positive and miss rates of the frozen eval in the same sentence; it never reaches the reviewer's verdict or a public page. **Open dependency:** the app has an access code but no user accounts, so "the run's owner" has to be defined (the session that created the run, or accounts) before the card can ship; until then F runs only in the local eval |
| 5 | Reference growth, label audit, vendor | **Targets: about 1,000 collection tracks (step 2; the set of step 0 has 496), then the whole commercial pack (8,802). No 10k or 100k.** **Audit:** the pack's per-track label is trusted only where it agrees with FMA's own license text for that track (automatic, counts in audio_eval_set.md); at the second rung a script opens 100 random FMA pages and compares the license link, and the developer reviews the mismatch list. **No fingerprint vendor** in the plan; revisit when decision 1 turns to "now" | Claude | reason: no source with per-track licences is larger than the pack, and its artists (not its tracks) limit the statistics, so more of the same tracks would not tighten the intervals much. A vendor is a purchase and changes the product, not the build |
| 6 | Bars | **Set as in `backend/evals/audio_set_bars.py`** (copied to `data/audio_eval/bars.json`, hashed into the freeze): the section 4 proposals, with false alarms gated at **1 %**, not 0.1 % | Claude | reason: 0.1 % needs about 3,000 negatives to show (zero errors in n tracks only bounds the rate at about 3/n); the set has a few hundred. 0.1 % is reported as that bound and becomes a gate at the second scale rung. D's bar is measured on the 36 held-out **synthetic** covers (re-played melodies, an easier case than real covers); real cover pairs do not exist yet |
| 7 | Does Part 2 feed Part 1? | **No for v1.** Later only as structured evidence with its own error rates, never as the model's reading of a score | Claude | same as the plan's recommendation; stage F's hint is owner-only (decision 4), which already keeps it out of the verdict |

## 8. Limits of this plan

- Only CLAP is measured. All other time, RAM and cost figures are estimates until the spike;
  nothing was run for steps 0 and 1 because the Mac was busy with retrieval experiments and
  they needed no model.
- Licences are now read from the sources (audio_licences.md); what remains `[W]` or `[E]` is
  speed, memory, cost and the size of the AcoustID database. Two things the texts do not settle:
  whether the Demucs weights may be used commercially, and what the NC training data of SONICS
  means for its MIT weights.
- The evaluation set is small in **artists** (the unit that matters, section 3.2): see
  [audio_eval_set.md](audio_eval_set.md) for the counts, the classes that are empty or only
  synthetic (covers, remixes, partly-AI tracks, different masters) and what each bar can and
  cannot show at that size. Synthetic items are made by code from licensed tracks and are not
  real covers, remixes or AI-assisted songs; a result on them is quoted as "synthetic".
- The evaluation can only cover music we may hold. Covers and samples of **commercial** music (the
  real use case) are tested locally on a few items and cannot be a published benchmark.
- A "no match" from any stage is not a clearance, and a "match" is a pointer to listen, not a
  finding of infringement.

## Sources

First version: search results of 16 December 2026. Licences, Modal and the data sources were
then read from the originals the same day (audio_licences.md has the exact files):

- AcoustID: [acoustid.org](https://acoustid.org),
  [AcoustID on Wikipedia](https://en.wikipedia.org/wiki/AcoustID),
  [pyacoustid](https://pypi.org/project/pyacoustid)
- Essentia: [licensing](https://essentia.upf.edu/licensing_information.html),
  [models](https://essentia.upf.edu/models.html),
  [models LICENSE](https://essentia.upf.edu/models/LICENSE)
- Discogs-VI: [dataset page](https://mtg.github.io/discogs-vi-dataset),
  [paper](https://arxiv.org/abs/2410.17400)
- SONICS: [paper](https://arxiv.org/abs/2408.14080),
  [model on Hugging Face](https://huggingface.co/awsaf49/sonics-spectttra-gamma-5s)
- Demucs: [repository (archived)](https://github.com/facebookresearch/demucs),
  [maintained repository, licence section of its README](https://github.com/adefossez/demucs),
  [weights on Hugging Face](https://huggingface.co/adefossez/HTDemucs)
- Landmark fingerprinting: [audfprint](https://www.ee.columbia.edu/~dpwe/LabROSA/matlab/audfprint/),
  [dejavu](https://github.com/worldveil/dejavu); A. Wang, "An Industrial-Strength Audio Search
  Algorithm", ISMIR 2003 (not fetched)
- Modal: [pricing](https://modal.com/pricing),
  [security and data retention](https://modal.com/docs/guide/security),
  [terms](https://modal.com/legal/terms)
- This repo: [audio_eval.md](../evaluation/audio_eval.md),
  [audio_spike.md](../evaluation/audio_spike.md), [deployment.md](deployment.md),
  [limitations.md](../limitations.md), `backend/src/music_rights_agent/audio/`
