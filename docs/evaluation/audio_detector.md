# Stage F: SONICS AI-music detector, measured

Run on 17 December 2026 (plan: [audio_check_plan.md](../design/audio_check_plan.md), 4.F; set:
[audio_eval_set.md](../design/audio_eval_set.md); licences: [audio_licences.md](../design/audio_licences.md)).
Code: `audio/detector.py`, `audio/vendor/sonics/`, `audio/stage_detector.py`; evaluation:
`evals/audio_detector_eval.py` and `evals/audio_detector_metrics.py`. Result file of the one
held-out run: `backend/data/audio_eval/heldout_runs/detector.json` (every score of every case).

## 1. The result in four sentences

1. **Format-matched, the detector does not separate Suno from human music.** On Suno tracks
   re-encoded like the human tracks of the set (16 kHz, mono, MP3 24 kbps) the AUC is **0.56**
   (95 % interval 0.50 to 0.62) and it flags **2 of 97** Suno tracks (2.1 %), **0 of 74** from the
   two newest versions v5.5 and v5. The bar (at least 90 % of v5.5 and v5) is missed by far.
   This holds with both resamplers (section 3b): redone with soxr, the resampler of production,
   it is again 2 of 97 and AUC 0.56.
2. **Its false-positive rate on human music is low at our threshold:** 2 of 688 human tracks
   (**0.29 %**, one-sided 95 % upper bound **0.91 %**, bootstrap over 105 artists 0 to 0.71 %).
   That bar (at most 0.5 % and an upper bound under 2 %) is **met**, but at the model's own cut of
   0.5 it flags 27 of 688 (3.9 %).
3. **At the original Suno quality it does find some:** with the audio of the frozen reader AUC
   0.86 and 41 % of the tracks (v3.5 and v4: all 16; v5.5: 34 %; v5: 25 %); **with soxr, the
   production resampler, AUC 0.73 and 27 % (26 of 97; v5.5 21 %, v5 8 %)**. Both rows are
   confounded by the file format (section 4) and their false-positive rate cannot be measured (we
   have no human tracks of that quality).
4. **So the stage ships as a hint that says what it misses:** "flagged 2 of 688 human tracks and
   2 of 97 Suno tracks of the same format", and a "not flagged" is explicitly **no sign that a
   person made the track**. Owner only (section 6).

## 2. What was run

- **Model.** SONICS SpecTTTra (Rahman et al., ICLR 2025), code and weights MIT, the authors'
  checkpoints `awsaf49/sonics-spectttra-{alpha,beta,gamma}-120s` at pinned commits with the
  SHA-256 of each weight file in `audio/constants.py`; the dataset (CC BY-NC) is not used. The
  model code is vendored (`audio/vendor/sonics/`, inference only; the package installs only from
  GitHub and imports its training code). Not the 5 s variants (F1 0.76 to 0.78 in the paper).
- **Identical to the authors' code.** In a scratch environment with torchaudio and timm the
  vendored model and the authors' `HFAudioClassifier` gave **bit-identical** features and logits
  on three inputs (the two example songs of the authors' demo space and noise): max difference 0.
- **Recipe** (the repository's validation rule): audio at 16 kHz; one stretch of 120 s (the track
  zero-padded at the end if shorter, else the stretch starting at 3/4 of the slack); divided by
  its standard deviation; sigmoid of the logit = probability of "synthetic". The rest of a long
  track is **not scored**; the result says which stretch was.
- **Where it runs.** **CPU** for every measurement here (the held-out run too). MPS is tried first
  (`AUDIO_DEVICE=auto`) but the machine of this evaluation (macOS 14.7, PyTorch 2.15) **aborts the
  whole process on any `nn.Linear` on MPS** (an Objective-C exception that no `try/except` sees;
  the probe is in a child process, `detector.mps_usable`). CPU there: 0.4 s for a 200 s track once
  loaded, 1.8 s to load, about 520 MB peak process size. The held-out run took 17 minutes for
  1,329 cases including the audio transforms. On a Mac mini M4 with macOS 15.3 MPS works: 0.08 s
  against 0.25 s per track, scores equal to the sixth decimal, so these error rates hold there
  too ([audio_device.md](audio_device.md)).
- **Cases** (frozen, `cases.csv`): human `f_human` (688 held-out, 312 dev; as they are: MP3 24
  kbps, 16 kHz mono), `f_human_codec` (MP3 128, 150 each), Suno `f_ai` (original), `f_ai_codec`
  (MP3 128 and `pack_like`: mono, 16 kHz, MP3 24 kbps; 97 held-out, 35 dev), and the 100 / 40
  synthetic partly-AI tracks. The audio is exactly `audio_set_query.query_audio`: 16 kHz mono for
  all rows, the Suno files resampled by the frozen reader (scipy `resample_poly`).
- **Protocol.** Dev partition: the three variants, the threshold rule. **Fixed in
  `audio/constants.py` before the held-out run:** the variant with the best dev AUC in the
  headline row (alpha, 0.56; all three were near chance) and the threshold 0.78 = the lowest at
  which at most 0.5 % of the 312 dev human tracks are flagged (1 of 312). Then **one** held-out run
  (the script refuses a second one). Nothing was tuned on it.

## 3. Held-out results (threshold 0.78)

| Row (what the detector was asked) | n | flagged | rate (95 % Clopper-Pearson) | AUC against the human tracks |
|---|---|---|---|---|
| **Human tracks as they are** (false positives) | 688 | 2 | **0.29 %** (0.04 to 1.05 %; upper 0.91 % one-sided) | |
| Human tracks, MP3 128 | 150 | 0 | 0 % (0 to 2.4 %) | |
| **Suno `pack_like`** (format-matched, the headline) | 97 | 2 | **2.1 %** (0.3 to 7.3 %) | **0.56** (0.50 to 0.62) |
| Suno MP3 128 | 97 | 12 | 12 % (6.6 to 21 %) | 0.41 (0.34 to 0.49) |
| Suno original quality (confounded, section 4) | 97 | 40 | 41 % (31 to 52 %) | 0.86 (0.82 to 0.90) |

By Suno version, flagged: **`pack_like`** v3.5 2 of 7, v4 0 of 9, v4.5-all 0 of 7, **v5 0 of 36, v5.5
0 of 38**. Original quality: v3.5 7 of 7, v4 9 of 9, v4.5-all 2 of 7, v5 9 of 36, v5.5 13 of 38. MP3
128: v3.5 7 of 7, v4 2 of 9, v4.5-all 0, v5 0, v5.5 3 of 38. The older versions (the model was
trained on earlier generators) are found at full quality; the newer ones are mostly not.

False positives by genre (human, as they are; one-sided upper bound in brackets): Experimental 1 of
116 (4.0 %), Instrumental 1 of 80 (5.8 %), Rock 0 of 134 (2.2 %), Hip-Hop 0 of 117 (2.5 %), Folk 0 of
76 (3.9 %), Electronic 0 of 68 (4.3 %), Classical 0 of 32 (8.9 %), Pop 0 of 27 (10.5 %),
International 0 of 23 (12.2 %). No genre has enough tracks for a bound below 2 %; the **overall**
bound is the quotable one.

**Partly-AI (synthetic mixes, reported, not gated; 25 each):** flagged at original quality:
`section25` 5, `section50` 10, `section75` 12, `layer_m6` 12; `pack_like`: 0, 0, 1, 1. No share is
detected at 90 %, so the card says it is for whole tracks and not for parts.

**Bars** (`audio_set_bars.py`): false positives at most 0.5 % with an upper bound under 2 %:
**met**. True-positive rate at least 90 % on v5.5 and v5 in the `pack_like` row: **missed** (0 of 74).
The bar's own consequence: "shown with the measured miss rate in the sentence, or off".

## 3b. The same rows with soxr (production resampler), second held-out look

The first run fed the detector the frozen reader's audio: Suno files resampled from 48 kHz to 16
kHz with scipy `resample_poly`. Production (`detector.prepare`) uses soxr, and the score of one
song depends on it (section 4). So the Suno rows were redone the way production does it: the file
at its own rate, mono, soxr to 16 kHz, **then** the frozen transform (`pack_like`, `mp3_128`, or
none) with the same seeded generator. The human tracks are 16 kHz files that no resampler touches:
their scores are those of the first run. Variant, threshold (0.78) and cases are unchanged; nothing
is tuned. This is a **second look at the held-out partition**, made on the developer's explicit
request (17 December 2026), kept in its own file `heldout_runs/detector_soxr.json`; the first
result stands as it was.

| Suno row (n = 97) | frozen reader (`resample_poly`): flagged, AUC | **soxr: flagged, AUC** |
|---|---|---|
| **`pack_like`** (format-matched, the headline) | 2 (2.1 %), 0.564 (0.50 to 0.62) | **2 (2.1 %; 0.3 to 7.3 %), 0.560 (0.50 to 0.62)** |
| MP3 128 | 12 (12 %), 0.414 | 12 (12 %; 6.6 to 21 %), 0.418 (0.34 to 0.49) |
| Original quality (confounded) | 40 (41 %), 0.862 (0.82 to 0.90) | **26 (27 %; 18 to 37 %), 0.730 (0.66 to 0.80)** |

By version with soxr, flagged: **`pack_like`** v3.5 2 of 7, v4 0 of 9, v4.5-all 0 of 7, **v5 0 of 36,
v5.5 0 of 38** (identical to the first run). Original quality: v3.5 7 of 7, v4 8 of 9, v4.5-all 0
of 7, v5 3 of 36, v5.5 8 of 38 (first run: 9 of 9, 2 of 7, 9 of 36, 13 of 38).

**What this says.** The headline does not depend on the resampler: the MP3 encoder at 24 kbps
removes what the two resamplers differ in, so the 16 kHz row is the same either way. The
original-quality row does depend on it: with soxr the detector finds a third fewer Suno tracks
(27 % instead of 41 %, AUC 0.73 instead of 0.86). The first run's 41 % was therefore partly an
artefact of `resample_poly`; **27 % is the figure for what production does**. The false-positive
numbers are unchanged (human audio is not resampled). Both bars keep their verdict (met / missed).
The card's rates (`DETECTOR_RATES`) are the format-matched ones and stay as they are.

## 4. How far to trust this

- **The format confound is real and is what the headline guards against.** The human tracks are
  24 kbps MP3 at 16 kHz and the Suno files 48 kHz at about 190 kbps. The original-quality row
  (AUC 0.86) may measure bandwidth, not generation; the format-matched row (0.56) removes that and
  leaves nothing. Both rows are reported; only the second counts.
- **Why it fails here is not established; the high band is the suspect.** The model's mel
  filter bank stops at 8 kHz, which is also all a 16 kHz file can hold, and a 24 kbps MP3 may keep
  little of it (not checked). We cannot say from this data whether a better-quality collection
  would give a usable detector: we do not have human tracks of that quality. What we can say is that **on the 16 kHz pack the detector does not work**, and that
  uploads in better quality are **outside what was measured** (the card says so).
- **The score depends on the resampler.** The same 48 kHz example song scored 0.12 with soxr
  (librosa's default, the authors' demo) and 0.47 with scipy's `resample_poly`. `detector.prepare`
  uses soxr; the frozen reader used `resample_poly` for the Suno files. Measured in section 3b:
  **no effect on the format-matched row** (2 of 97 either way), a large one on the
  original-quality row (41 % against 27 %).
- **Thresholds.** The model's own 0.5 flags 27 of 688 human tracks (3.9 %): unusable as a "flag".
  0.78 comes from 312 dev human tracks (52 artists), so its false-positive rate on other music
  carries the error of that sample; the held-out interval is what to quote.
- **Suno only, one creator, no Udio or open models** (eval-set limits 3 and 4); the human tracks
  are 105 artists of one platform's pack. **Synthetic partly-AI tracks are not real ones.**
- **One 120 s stretch per track.** A longer track is judged on 120 s from the 3/4 point; a
  detector that averaged several stretches was not tried.

## 5. The three variants on the dev partition (before the choice)

| Variant | Threshold (rule) | AUC `pack_like` | Suno `pack_like` flagged | Human flagged at 0.5 | AUC original |
|---|---|---|---|---|---|
| alpha-120s | 0.78 | **0.56** | 0 of 35 | 15 of 312 | 0.88 |
| beta-120s | 0.50 | 0.38 | 0 of 35 | 1 of 312 | 0.69 |
| gamma-120s | 0.50 | 0.50 | 2 of 35 | 0 of 312 | 0.73 |

## 6. In the product

- **Off by default.** Stage F runs only with `AUDIO_MODE=check`, `AUDIO_NONCOMMERCIAL=true` **and
  its own switch `AUDIO_DETECTOR=true`**; otherwise it is not in the job's `expected_stages` and the
  card has no detector section. The result of this page stays documented either way. With the
  switches on it is added to the job (`LocalWorker`); the
  extra is `audio-detector` (soxr), installed by `scripts/setup_audio.sh`; the weights (75 MB) come
  from the pinned revision on first use, are hash-checked and loaded with `weights_only=True`.
- **The card** says "The detector flags / does not flag typical Suno or Udio artefacts in this
  track", then in the same paragraph what it got wrong in our test (the numbers above), the score
  and threshold, the stretch it looked at, that it does not detect edited, mixed or other-tool AI
  parts, and, because it misses 98 % of the format-matched Suno tracks, that **"not flagged" is no
  sign that the track was made by a person**. Never "AI-generated: yes or no". It does not touch
  the verdicts.
- **Owner only.** The stage carries `owner_only: true` and `audio/check_bands.banded_job(...,
  owner=False)` removes it. There are no accounts yet, so every caller with the access code is the
  owner; the enforcement is one argument at the place that will know the viewer.
- **Decision (17 December 2026, the developer):** off by default because of the numbers above;
  the plan's alternative for a missed bar was "off". Turning it on is a deliberate act.

## 7. Reproduce

```bash
cd backend && scripts/setup_audio.sh
uv run --extra audio --extra audio-build --extra audio-detector \
  python evals/audio_detector_eval.py --variant all           # dev, three variants
uv run ... python evals/audio_detector_eval.py --partition heldout   # refuses: already run
uv run ... python evals/audio_detector_eval.py --variant alpha-120s --resampler-check
uv run ... python evals/audio_detector_soxr.py                    # dev, Suno rows with soxr
uv run ... python evals/audio_detector_soxr.py --partition heldout   # refuses: already run
```
