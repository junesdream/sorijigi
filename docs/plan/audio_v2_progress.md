# Audio v2: progress

A long run on `feat/integrate` in four phases, in order. Each phase adds a short summary here when
it ends: what changed, what was measured, what shipped and what did not. Nothing is committed by
these runs; ruff and pytest are run by the developer.

## Phase 1: UX, report text, top bar, CLAP over the landmark references (20 December 2026)

**Changed**

- **Audio card:** one result line on top (`lib/audio-summary.ts`): the strongest *high* or
  *medium* hint with its title, artist and check ("Strong match: “Drunk” (Chamomile) in “Matching
  passages”…"), else "No clear match: N weak hints in M checks, likely chance" or "No match in M
  checks"; a detector flag is appended (owner only). The stages are folded under "Details of each
  check" (`<details>`, printed open). The disclaimers are said **once**, at the end of the card;
  the "does not show originality" sentence is gone from every empty stage.
- **Report:** "Based on your description – the audio itself is not analysed" was wrong once an
  audio check exists. Now: "The verdicts are based on your description, not on the audio.", plus
  "The audio results are shown separately and do not change them." when the run has audio.
- **Top bar:** a long email is cut before the "@" and keeps its domain (`max-w-48`); the menu shows
  it whole.
- **Stage G over the landmark references:** `data/audio_style/` (496 CLAP embeddings, float16,
  committed like `data/audio_refs`; `scripts/style_refs.py build`), its own Chroma collection
  (`audio_style`, added in batches), selected by stage G and by C's stems when present. Full mode's
  28 references are untouched.

**Measured** ([audio_style.md](../evaluation/audio_style.md)): at 496 references the top-1 score
separates copies from unrelated songs with an **AUC of 0.79** on dev (bar G: 0.90). Unrelated songs
reach a median of 0.76, another piece by the same pianist 0.98. **So G has no bands at this size**
(`STYLE_BAND_LIMITS = None`, as the bar prescribes): it lists the three nearest references, says
once why there is no strength, and never makes the summary line. `band` is nullable in the API.

**Tests:** full Playwright suite 360 passed, 30 skipped (desktop and mobile-390; new: summary
line strong/weak/nothing, details folded, the 496-set list without strength, long email); pytest
added for the second collection, batching, `license_check`
and the unbanded set (not run here).

**Open:** the 30 s false-medium finding of stage B stays in `docs/limitations.md`; Modal's volume
needs `data/audio_style` (deploy plan, step 6).

## Phase 2: the whole FMA commercial pack as references (20 December 2026)

**Changed**

- All 13 shards of the pinned pack (8,802 tracks) are local (git-ignored cache). Their licences went
  through the eval set's audit (`scripts/pack_collection.py`): 6,356 pass. The eval set's 504
  queries and negatives, and **26 twins** (the same recording as an eval track under another FMA id;
  `scripts/pack_dedupe.py`), are kept out: **5,825 references, 670 artists, 346 hours.**
- The production landmark index (`data/audio_landmark`) is that pack, `hashbits` 21 (808 MB on
  disk, +0.8 GB RAM, loaded in 0.3 s; `LANDMARK_HASHBITS = 21`). The 496-track index stays as
  `data/audio_landmark_496`.
- Stage G (and the stems of C) search the same 5,825 tracks: `data/audio_style` (6 MB float16 +
  manifest, committed), Chroma collection `audio_style`.
- `evals/audio_landmark_eval.py --index` measures a saved index; negatives that are twins of an
  indexed track are left out by a rule fixed before the held-out run (2 held-out negatives).

**Measured** ([audio_landmark_index.md](../evaluation/audio_landmark_index.md) section 6,
[audio_style.md](../evaluation/audio_style.md) section 3b)

- Before the twins were removed, 7 dev negatives scored up to 10,333: the pack holds re-uploads.
- **Stage B, held-out, once (325 negatives):** copies and 10-30 s excerpts 99-100 %, 5 s 92.5 %,
  offsets 96-100 %: **bar B met.** Mixes 61-73 % and splices 66 % (361 tracks: 73-90 %). Limits:
  full length **30**, under 60 s **11**, under 20 s the matcher's floor **5** (were 23 / 10 / 8),
  now in `LANDMARK_LIMITS`. The four strongest negatives share audio with a pack track (an
  instrumental, remixes), so the limit is conservative.
- **Stage G at 5,825:** dev AUC **0.69** (0.79 at 496): **no bands** (unchanged decision).
- Twins *inside* the pack were not removed; a hit can name either id of a re-upload.

**Not done:** the cover index of stage D (off by default) still holds the eval collection, not the
pack; a held-out run of G at 5,825 (nothing to confirm without bands); Modal's volume needs the new
index and `data/audio_style` (deploy plan, step 6).

### Phase 2, addition: commercial recognition APIs and stage A2 (21 December 2026)

**Researched** (public pages only, no sign-up, no request;
[audio_recognition_apis.md](../evaluation/audio_recognition_apis.md)): AudD publishes its prices
($5 a month for 1,000 requests, then $5 per 1,000; down to about $2 per 1,000 at volume), a trial
(300 requests, 14 days, no card) and terms that allow showing and caching results on paid plans.
ACRCloud has a 14-day trial without a card but its prices are behind a login and its terms allow
customer-facing Music Recognition only where an order says so. Audible Magic is sales only;
AcoustID's commercial terms are on another site (not read); ShazamKit has no server-side API.

**Prepared** (off by default): stage A2 with AudD (`audio/recognition.py`,
`audio/stage_recognition.py`, `AUDIO_RECOGNITION=audd`, `AUDD_API_TOKEN`). It sends three 12 s
excerpts (3 requests, $0.015 per check on the smallest plan); no score comes back, so **no band**.
It is the only stage that sends audio: `GET /health` reports `audio_excerpts_sent` and the upload
form then says that excerpts go to AudD. Card: a "Recognition service" section and a summary line
for a named recording; texts in en, de and ko.

**Tested** against a fake only: `tests/audio/test_audio_recognition.py` (httpx MockTransport),
two Playwright tests (audio-check and the form; the three specs touched: 58 passed). Not
measured: no paid call was made, so its error rates are unknown (section 4 of the doc says how
to measure it for about $5).

## Phase 3: AI detection v2 (20 December 2026)

**Built:** full-quality human audio with a usable licence (FMA's `fma_small.zip`, SHA-1 checked:
1,043 of 8,000 clips are CC BY / CC0 / public domain), 673 more CC BY Suno tracks for training
(hash-checked), and a logistic-regression probe on the app's CLAP embeddings
(`evals/audio_probe_*.py`, `evals/probe_stats.py`). Everything on 30 s clips, both sides re-encoded
alike (MP3 128 kbps, 44.1 kHz) for the headline row. MERT was not used (it needs
`trust_remote_code`).

**Measured** ([audio_detector_probe.md](../evaluation/audio_detector_probe.md)), held-out once:
AUC **0.996**; human clips flagged **1 of 667** (upper bound 0.71 %, bar met); Suno v5.5 **34 of 38
(89.5 %)**, v5 **24 of 36 (67 %)**: the 90 % bar is **missed**. Held out by generator (dev):
trained without v5.5 it finds 37 % of v5.5. SONICS cannot be compared on 30 s clips (its padding
makes it flag 93 % of the human clips). One creator made every Suno track: the real rate is likely
lower.

**Shipped:** nothing. Stage F is unchanged.

## Phase 4: cover v2 (20 December 2026)

**Built:** Discogs-VINet (MIREX 2024 checkpoint, MIT, trained on YouTube audio: non-commercial)
vendored for inference (`audio/vendor/vinet/`, `audio/vinet.py`); the checkpoint (a pickle) only
from the pinned commit, SHA-256 checked, `weights_only=True`, strict load. Sanity check: excerpts,
transposed copies and whole tracks find their own reference 12 of 12.

**Measured** ([audio_cover_vinet.md](../evaluation/audio_cover_vinet.md)), same cases as stage D,
way and limit fixed on dev, held-out once: **6 of 36** synthetic covers found (17 %) at 5 of 327
false alarms; Essentia's stage D found 25 of 36 on the same cases. **Bar D missed.** The synthetic
covers (synthesizer replays of transcribed notes) suit a chroma method and are unlike the real
covers VINet learned from; real covers with a usable licence are still missing.

**Shipped:** nothing; nothing to recalibrate. Stage D stays Essentia, off by default.

## Checks of this run

- Frontend: phase 1 ran the full Playwright suite (360 passed, 30 skipped). Stage A2 (21 December)
  changed the form and the card: tsc and eslint clean, and the three specs it touched
  (`audio-check`, `audio-check-form`, `i18n-messages`) gave 58 passed. The full suite was not run
  again after A2.
- Backend: pytest and ruff are the developer's. New tests: `test_audio_vinet.py`,
  `test_audio_probe_stats.py`, `test_audio_recognition.py`. Additions to `test_audio_refs.py`,
  `test_audio_bands.py`, `test_audio_jobs.py`, `test_audio_modal_worker.py`. Changed limits in
  `test_audio_check_model.py` and `test_audio_landmark.py`.
- Held-out runs (one each, refused a second time): `landmark_audio_landmark_pack.json`,
  `probe.json`, `cover_vinet.json` in `backend/data/audio_eval/heldout_runs/`.
