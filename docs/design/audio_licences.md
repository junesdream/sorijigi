# Part 2 audio check: licences, read from the sources

Read on **16 December 2026** from the repositories' own LICENSE files, the model and dataset
cards, and the providers' terms pages (fetched with `curl`, not from search summaries). It
replaces every `[E]` and `[W]` licence statement of
[audio_check_plan.md](audio_check_plan.md). The short hash is the SHA-256 (first 12 hex digits)
of the file as read, so a later change is visible. **Not legal advice**; where the text is
unclear the table says so instead of guessing.

## 1. Result per component

| Component | Licence as written | Commercial use | Where read |
|---|---|---|---|
| audfprint (stage B) | MIT, "Copyright (c) 2014-5 Dan Ellis, Columbia University, and Google" (`4126a69d3890`) | yes | `dpwe/audfprint` LICENSE. Last push 2019-09-24: unmaintained, usable as is |
| dejavu (stage B, alternative) | MIT, "Copyright (c) 2013 Will Drevo" (`3825200a5020`); file is `LICENSE.md` | yes | `worldveil/dejavu`. Last push 2024-04-22; needs MySQL or PostgreSQL |
| Basic Pitch (stage E) | Apache-2.0, "Copyright 2022 Spotify AB" (`929c910bae21`); `pyproject.toml`: `license = { file = "LICENSE" }`; the TensorFlow, CoreML, TFLite and ONNX models ship in the same repository | yes | `spotify/basic-pitch`. Last push 2025-11-13 |
| SONICS code and weights (stage F) | README: "**MIT License** for code and models"; LICENSE MIT "Copyright (c) 2023 awsaf49"; model card `license: mit` (`fcdda26c8382`) | code and weights: yes (see the next row) | `awsaf49/sonics`, `awsaf49/sonics-spectttra-gamma-5s` |
| SONICS dataset | "**CC BY-NC 4.0** ... solely created for research purposes and should not be used for commercial purposes" (`1adab4c9c50d`); 32.6 GB; real songs are from YouTube | **no** | `awsaf49/sonics` dataset card |
| Demucs code (stage C) | MIT, "Copyright (c) Meta Platforms, Inc. and affiliates" (`cf9b17822d1f`) | yes | `adefossez/demucs` (active, push 2026-10-26; the README announces v4.1.0 with the weights on Hugging Face, dated "11/07/2026"). `facebookresearch/demucs` is archived |
| Demucs weights | README: "**The license of the weights is not clear**: MusDB contains some data that were only usable for research purpose. I sadly cannot help granting a license ... The 6 source variant of htdemucs was trained only on Meta internal dataset, which likely means CC-NC-BY license is applicable" (`2abed9c9af52`). The Hugging Face card for `adefossez/HTDemucs` has **no licence field** (`b34c13f1b6c3`); the plan's earlier "license: mit" was wrong | **unresolved**; treat as research only | `adefossez/demucs` README, "License" |
| Essentia library (stage D) | AGPL-3.0 (`857d4e8afe59`); the licensing page: "available under an open licence, Affero GPLv3, **for non-commercial applications** ... Contact Music Technology Group (UPF) for ... a commercial licence" | AGPL if the source is offered; the maker frames it as non-commercial, a commercial licence exists | `MTG/essentia` COPYING.txt, essentia.upf.edu/licensing_information.html. Dependencies (FFmpeg, Chromaprint: LGPL; FFTW, NNLS Chroma: GPL) have their own terms |
| Essentia models | the licensing page: "CC BY-NC-SA 4.0 ... for non-commercial use ... proprietary license upon request". The `models/LICENSE` file is **inconsistent**: header "Attribution-NonCommercial-**NoDerivatives** 4.0", body "You are free to: ... Adapt", link to the `by-nc-sa` legal code (`f0c076094cc0`) | **no** (both readings are NC) | essentia.upf.edu/models/LICENSE |
| librosa (stage D fallback) | ISC, "Copyright (c) 2013--2026, librosa development team" (`79aa4a8086d5`) | yes | `librosa/librosa` LICENSE.md |
| Discogs-VI / Discogs-VINet (stage D candidate) | code AGPL-3.0, **metadata CC BY-NC-SA 4.0** (the plan said CC BY 4.0: wrong), audio features "on request for non-commercial scientific research purposes only", audio from YouTube (`dd01fd489b81`) | **no** | `MTG/discogs-vi-dataset`. The model repository (`raraz15/Discogs-VINet`) was not read |
| AcoustID web service (stage A) | "**No commercial usage** — This service is provided for free for non-commercial use only. If you would like to use the service in a commercial application, please sign up". Max about 3 requests/s per user | **no** until a commercial plan | acoustid.org/webservice |
| AudD API (stage A2) | "Commercial use is allowed on all paid plans"; terms (2026-07-07): results may be displayed to our users and cached; our users' terms must be "at least as protective of AudD"; audio "fingerprinted and then discarded" (FAQ) | **yes, on a paid plan** | audd.io/pricing, audd.io/terms; all vendors compared in [audio_recognition_apis.md](../evaluation/audio_recognition_apis.md) |
| AcoustID data | fingerprint and metadata database CC BY-SA 3.0; MusicBrainz mapping CC0; server MIT | the data terms are SA (not copied into our data) | acoustid.org/license |
| Chromaprint, `fpcalc` | "Chromaprint's own source code is licensed under the MIT license, but we include some parts of the FFmpeg library, which is licensed under the LGPL 2.1 ... as a whole ... LGPL 2.1" (`562cfe59627e`) | yes, with LGPL duties if distributed (a separate `fpcalc` binary is the simple way) | `acoustid/chromaprint` LICENSE.md |
| pyacoustid | MIT, "Copyright (c) 2011-2019 Adrian Sampson" (`a4f46a7a36f0`) | yes | `beetbox/pyacoustid` |
| CLAP `laion/clap-htsat-unfused` (stage G) | model card Apache-2.0 | yes | Hugging Face API, revision pinned in `audio/constants.py` |

## 2. What this means

- **Clear for a commercial product today:** audfprint or dejavu (B), Basic Pitch (E), CLAP (G),
  librosa, `pyacoustid` and `fpcalc` (the client side of A).
- **Not clear or not allowed commercially:** the AcoustID *service* (A), the Demucs *weights*
  (C), Essentia and its models (D), Discogs-VI (D), and SONICS (F: the code and weights are MIT
  but were trained on a CC BY-NC dataset; no text says whether the NC terms follow the weights,
  so this is a question for a lawyer, not a reading).
- **Nothing in the dataset licences blocks the evaluation set** as built here (section 3).
- **Fingerprint limits of audfprint** (from its README, relevant to build step 3): the default
  time field is 14 bits, 23 ms per step, so times past about 380 s alias (tracks up to 600 s need
  `--maxtimebits 16`, which cuts the track ids from 262k to 65k); each fingerprint bucket holds
  100 entries and drops entries at random when full (the Matlab version worked with 100k+ tracks).

### How the non-commercial parts are kept apart (decision, see the plan)

One setting, `AUDIO_NONCOMMERCIAL` (off by default, `config.py`). Every stage declares a licence
class, `clear` or `noncommercial`, in one registry, `audio/stages.py` (`allowed(stage, settings)`;
written with stage A, the first stage that needs it):

| Stage | Class | Why |
|---|---|---|
| B landmark, E melody, G style | `clear` | MIT, Apache-2.0, Apache-2.0 |
| A AcoustID | `noncommercial` | service terms; the flag also covers the key |
| A2 recognition (AudD) | `clear` | paid plans allow commercial use; off unless `AUDIO_RECOGNITION=audd` and `AUDD_API_TOKEN` are set (paid, and it sends audio excerpts) |
| C Demucs | `noncommercial` | weights unclear. Built: `demucs` 4.1.0 (MIT) installed outside the lock, the weights pinned and hash-checked (safetensors, no pickle) |
| D cover (Essentia) | `noncommercial` | AGPL framed as non-commercial; only HPCP and the two cover-similarity algorithms are used, **no model file** (so the NC models do not apply); the `librosa` variant would be `clear`. E (Basic Pitch, Apache-2.0) is `clear` and only adds to D's scores |
| F SONICS | `noncommercial` | trained on an NC dataset; also owner-only (plan, section 7). Built: the code is vendored (`audio/vendor/sonics/`, MIT notice kept), the dataset is not used |

Stage A is the first one built behind it (`audio/acoustid_lookup.py`, `from_settings` returns
nothing while the flag or `ACOUSTID_API_KEY` is missing; the evaluation script calls the service
on purpose). With the flag off the stage does not load, `/health` does not list it and the UI does not show
a card. Turning it on is the developer's statement that the use is non-commercial (or that the
licences were bought). The same table is in `docs/limitations.md` once a stage ships.

## 3. Data sources (what the evaluation set may contain)

| Source | Licence as written | Used | Note |
|---|---|---|---|
| FMA commercial pack, Hugging Face `benjamin-paine/free-music-archive-commercial-16khz-full` | card: CC-BY 4.0 for the compilation; "each file has its license attached"; 10 labels, of which only CC0 1.0, Public Domain Mark 1.0 and CC-BY 1.0-4.0 are used (`057bfdd0bac8`) | yes | **8,802 tracks in 13 shards (10.5 GB), not about 100k** as the plan guessed. The label is cross-checked against FMA's own license text per track |
| FMA metadata (`fma_metadata.zip`) | CC BY 4.0; SHA-1 checked against the FMA README | yes | artist, album, genre, license text |
| ccMixter | per upload (`license_url` in the API); only CC BY and CC0 | yes | links `sources`/`remixes` are the ground truth of the pairs |
| `robertbschuette/suno-ai-music-dataset` | CC BY 4.0; made by the author on a Suno Pro plan (their words), so the licensor is the creator | yes | the card names V5.5, the index lists v2 to v5.5 |
| SONICS dataset | CC BY-NC 4.0, research only | **no** | NC, YouTube audio |
| `blanchon/udio_dataset` | the CC0 label covers "the compilation, the shard structure, and the JSON metadata"; "does not override the Udio Terms of Service ... clear those rights yourself" | **no** | audio rights not cleared |
| `nyuuzyou/suno` | metadata and URLs only (CC0 label) | no | no audio |
| Musopen (Internet Archive collection) | per item: CC0 or Public Domain Mark on 6 of 34, no licence field on the rest | no | 34 items, one recording per work (the "Compressed" and plain copies are the same recording): no same-work pairs |
| Covers80, SHS100K, Da-TACOS | commercial audio or YouTube links | no | local testing only, never in the set |

Suno's own terms were not read; the set relies on the dataset author's licence and statement.
A reader who doubts that statement can drop `suno_cc` from the manifest: the stage F cases
for AI tracks disappear and nothing else changes.

**Synthetic (derived) items.** The 293 synthetic items of the eval set (covers re-played from a
transcription, cut-ups, Suno audio mixed into human tracks) are adaptations of the items above,
so each carries its parents' licenses ("derived from CC-BY 4.0, CC0 1.0", the attribution names
the tracks). CC0, PD and CC BY allow adaptation; CC BY needs the attribution, which is in the
manifest. A cover made from a transcription keeps the composition and the recording's notes, not
its sound; it is treated as derived all the same. The audio is not committed and not published.
The Basic Pitch package is Apache-2.0 and its weights ship with it (not a licence class issue:
it only builds test data).

## 4. Modal (worker, later)

From modal.com/docs/guide/security (data privacy) and the Software as a Service Agreement
(effective May 2026), read 16 December 2026:

- **Functions** (`.remote`, `.spawn`, `.map`, web functions): inputs and outputs are kept
  **up to 7 days, then deleted**. An uploaded track passed as a function argument is therefore
  stored by Modal for up to a week.
- **Servers, Endpoints and Model APIs: zero data retention**: "Request and response payloads
  are never written to disk and pass through Modal only as in-flight network traffic". Anything
  written to stdout or stderr is a container log (1 day on Starter, 30 days on Team), so the code
  must never log payloads.
- Volumes and Images persist until deleted; memory snapshots 30 days.
- The Agreement: the customer keeps all rights in Customer Data; Modal may use it only to
  provide the service; sub-processors are listed at trust.modal.com/subprocessors.

**Consequence for the decision "no audio retention + user notice":** send the audio to a Modal
**Server/Endpoint** (a streaming HTTP request), not to a `.spawn` function; read the result from
the same response or a status endpoint that holds only results. That is a design change to
plan section 3.5 (jobs via `spawn`). The notice still has to say that the audio leaves the
backend and is processed, not stored, by a sub-processor. Billing or abuse logs outside the
payload were not checked.
