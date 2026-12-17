# Audio check: cover and melody (stages D and E)

Measured on 17 December 2026 on the frozen audio eval set
([audio_eval_set.md](../design/audio_eval_set.md)). Question: does the harmony of a track
(stage D, Essentia chroma alignment) find the reference it is a cover of, at 1 % false alarms, and
does the melody line (stage E, Basic Pitch) add to it? **Only against synthetic covers, because
the set has no real ones** (re-played notes of a reference on another instrument: section 1).

**Result: D finds about two thirds of the synthetic covers (25 of 36 at the limit fixed before the
run) but missed its bar: at that limit 18 of 327 negatives (5.5 %) were also flagged, against the
1 % the bar allows, and one negative reached the "high" band. E found none (0 of 36) and adds only
false alarms. Both stay off by default** (`AUDIO_COVER=false`; the code, the index builder and the
card are built). With the limit taken from the held-out negatives themselves (so no longer an
unbiased number) D finds 23 of 36 (64 %, 95 % interval 47 to 81 %) at 3 false alarms in 327.

## 1. What was built

| | Stage D (harmony) | Stage E (melody) |
|---|---|---|
| Code | `audio/cover.py` | `audio/melody.py` |
| Library | Essentia 2.1b6 (AGPL-3.0; no model file is used), extra `audio-cover` | Basic Pitch 0.4.0 (Apache-2.0), its ONNX model; installed by `scripts/setup_audio.sh` outside the lock |
| Feature | HPCP (12 pitch classes), frame 4096 and hop 2048 at 16 kHz, then 4 frames averaged: one frame per 0.51 s | the notes of the recording; the highest note of every onset (starts within 80 ms) is the melody line; its steps in semitones, clipped to +-2 |
| Comparison | `ChromaCrossSimilarity` (5 frames stacked, 9.5 % binarisation, the key of the reference shifted to the best fit) then `CoverSongSimilarity` (`serra09`, symmetric): the best local alignment of the query inside the reference | local alignment (Smith-Waterman: +2 match, -1 mismatch, -1 gap) of the two interval rows |
| Score | the raw score depends on the length of the reference and on how static the music is, so it is read against the other references: **z** = standard deviations above their median (`audio/spread.py`) | the same z |
| Query | the first 90 s of the upload | the same |

D+E is the sum of the two z of a reference. The search is over every reference (no shortlist):
the pooled chroma costs about 15 ms per pair. Both indexes are built once by
`scripts/cover_index.py build` into `data/audio_cover/` (git-ignored; the chroma is about 10 KB
per track as float16, the melody rows a few KB). The worker offers D only with
`AUDIO_NONCOMMERCIAL`, `AUDIO_COVER` and an index (otherwise the stage says why it is
unavailable); the card writes "may be a cover of it or built on it", never "copy". The bands come
from the measured limits in `audio/constants.py` (`COVER_LIMITS`, section 5).

**The synthetic covers** (`audio_set_render.py`): a 60 s stretch of a reference is transcribed by
Basic Pitch and played again by an additive synthesizer, in four variants (`organ`: same key and
tempo; `pluck_up2`: +2 semitones; `square_slow`: tempo x0.9; `bell_down3_fast`: -3 semitones and
x1.1). Melody and harmony stay; the recording, the timbre, the drums and the singer go. 12 covers
(dev) and 36 (held-out, 22 artists, 9 per variant).

## 2. Protocol

- Collection: the partition's references and distractors (135 tracks on dev, 361 held-out). Queries:
  the covers (expected: their parent) and the negatives (`negative`: tracks not in the collection,
  stratified by genre; `negative_same_artist`: another album of a reference artist, 8, held-out
  only): 177 on dev, 327 held-out.
- A cover is **found** when its parent is the top reference and its z is above the limit. A negative
  is a **false alarm** when its top z is above the limit. The limit is the z that at most 1 % of the
  negatives exceed.
- **The limits were fixed on the dev negatives before the held-out run** (`COVER_LIMITS_DEV`: D
  6.47, E 3.14, D+E 6.77) and the held-out run, once (the guard of `audio_stats.py`, result
  `data/audio_eval/heldout_runs/cover.json`), used them unchanged. The limit that the held-out
  negatives give on their own is reported next to it.
- Intervals: 95 % bootstrap over artists (2,000 resamples). Bar (`audio_set_bars.py`, stage D):
  TPR >= 60 % on the held-out synthetic covers at <= 1 % false alarms on negatives, and no "high"
  band result on a negative. Bar of E: D's TPR up by >= 5 points at the same false-alarm rate.

## 3. Development (dev partition, 12 covers, 177 negatives, 135 references)

| Way | Limit (1 % of negatives) | Covers found | Parent first | Median rank | False alarms |
|---|---|---|---|---|---|
| D | 6.47 | 5 of 12 (organ 1, pluck_up2 1, square_slow 2, bell_down3_fast 1 of 3 each) | 6 | 1.5 | 1 of 177 |
| E | 3.14 | 0 of 12 | 1 | 12.5 | 1 of 177 |
| D+E | 6.77 | 5 of 12 | 6 | 1.5 | 1 of 177 |

What was tried before these settings were fixed (all on dev, 12 covers, so differences of one or
two covers are noise; no setting was picked for being best):

- **Without the z the stage does not work** (first study, chroma windows of 0.51 s without
  pooling): the raw alignment score of whole-track negatives reaches 124 while the covers score 8
  to 105: 0 of 12 above the best of 40 negatives; as z, 5.
- **Pooling and the cross-similarity settings** (parent first / covers above the best of 50 dev
  negatives): pool 4, stack 5, 9.5 % (the chosen one, Essentia's default): 6 / 5; pool 8: 6 / 5;
  stack 3: 5 / 5; stack 9: 6 / 5; binarisation (pool 4) 5 %: 5 / 5, 15 %: 6 / 5, 20 %: 3 / 3,
  30 %: 7 / 5; pool 8 with 15 %: 6 / 6; pool 8 with 25 %: 6 / 5. A plateau at 5 or 6 of 12.
- **No pooling** (frame hop 0.13 s, stack 9; 22 queries): parent first 5 of 12, 5 above the 10
  negatives, at 0.33 s per pair against about 0.015 s pooled: not used. **Warping the query in time**
  (x0.85 to x1.17, five times the cost): parent first 5 of 12, not better: not used.
- **Melody (E)**: exact interval n-grams of 4 to 6 steps, contour n-grams (up, down, same) of 7 to
  11, and the alignment above with steps clipped at 12, 2 and 1: the parent was first for at most
  3 of 12 and above the negatives for none. E was built with the best of them (clip 2) and
  fails the same way on held-out.

## 4. Held-out result (once)

| Way | Limit used (dev) | Covers found | 95 % interval (artists) | False alarms | "High" band on a negative |
|---|---|---|---|---|---|
| **D** | 6.47 | **25 of 36 (69.4 %)** | 53.1 to 84.8 % | **18 of 327 (5.5 %)** | 1 |
| E | 3.14 | 0 of 36 | 0 to 0 % | 13 of 327 | 3 |
| D+E | 6.77 | 25 of 36 (69.4 %) | 53.8 to 84.2 % | 29 of 327 | 4 |

- **Bar of D: missed.** The TPR condition (>= 60 %) holds, the false-alarm condition does not (5.5 %
  against 1 %), and one negative is in the "high" band. The reason is visible in the negatives: their
  top z has median 3.7 on dev and 4.1 held-out, but the 99th percentile is 6.3 on dev and 7.9
  held-out and the maximum 6.5 and 14.6. **The limit grows with the number of references** (135
  against 361: the best of more unrelated tracks is higher), as the landmark limits did
  (`audio_landmark_index.md`).
- **Bar of E: missed**: D+E finds the same 25 covers as D and raises the false alarms from 18 to
  29. Stage E is dropped from the default (`AUDIO_COVER_MELODY=false`); the code stays.
- With the limit of the held-out negatives themselves (z 7.9, which 3 of 327 negatives exceed):
  **D finds 23 of 36 (63.9 %, 46.7 to 81.1 %)** with 3 false alarms (0.9 %). That number is
  calibrated on the same negatives and its interval reaches below 60 %, so it does not meet the
  bar either, but it is the best estimate of what D does at about 360 references.
- Per variant at the dev limit: organ 5 of 9, pluck_up2 7, square_slow 6, bell_down3_fast 7. The
  variants with another key (+2, -3) or another tempo (x0.9, x1.1) are found as often as the
  unchanged one: what decides is the parent track. Two parents lose two covers each at the dev
  limit (`fma:21803`: z 5.6 and 5.7, parent first; `fma:2226`: 5.8 and rank 2); four covers do not
  find their parent at all (rank 20 to 257: z below 2).
- **The highest false alarm is a same-artist negative** (z 14.6): a track of another album of
  `fma:2120` ranks first against a reference of that artist. The protocol counts it as a false
  alarm; whether the two share a progression, a backing or a recording setup was not listened to.
  The other 7 same-artist negatives are at z 2.7 to 5.1.
- Time (the Mac mini M4, with other work running at the same time, so an upper bound): D 5.4 s per
  query over 361 references (2.4 s over 135), E 2.6 s, including the query's own chroma or
  transcription. The builder took 5.7 s per track with the melody (a smoke test of six tracks; the
  496-track index was not built, about 45 minutes by that rate).

## 5. What the code uses

`COVER_LIMITS_DEV` keeps the numbers that were fixed before the run. **`COVER_LIMITS`, which the
bands use, was set after it** from the held-out negatives (D 7.9, D+E 13.12; "high" from 7.0 above
that, which no held-out negative reaches: the highest, a same-artist one, is at 14.6), because a band at 6.47
would call 5.5 % of unrelated tracks "medium". It is valid for about 361 references; the
production collection has 496 and the limit has to be derived again at that size (and at every
size: a bigger collection raises it).

## 6. Limits

- **Computer-made covers only.** A synthetic cover keeps every note of the parent in the same
  order; a human cover has another arrangement, rhythm, voicing and often another structure. The
  result says nothing certain about real covers, and Covers80 or a licensed source of real pairs
  is still missing (`audio_eval_set.md`, section 5). D passing here would not have shown the card
  works on real covers either.
- **E is measured on its worst case, and perhaps unfairly.** It takes the highest note of a mix,
  which is often not the tune; Basic Pitch also hears the overtones of the additive instruments
  that played the covers, which may put the top note on a partial (a guess, not tested). The plan
  asked for the vocals stem (stage C); that was not tried, and a synthetic organ has no vocals.
- 36 covers from 22 artists: the interval of D's rate spans 32 points. 12 covers on dev. The
  settings of section 3 were compared on the same 12 covers, so none of them is a tuned optimum.
- The negatives are tracks of the pack and the queries are cut to 90 s; a whole-song comparison,
  a track with a long intro, or audio that is not music were not tried. The limit depends on the
  size of the collection (section 4) and was not measured at 496 or at 8,802 references.
- Timings come from a busy machine, one run, one CPU. The cost per pair grows with the product of
  the query's and the reference's length; the search over thousands of references would need the
  shortlist the plan describes (from stages B and G), which is not built.
- Essentia is AGPL-3.0: the worker's source must be offered to the users of the service (the
  repository is meant to go public; `audio_licences.md`).

## 7. Reproduce

```bash
cd backend
scripts/setup_audio.sh                                    # essentia and basic-pitch, once
uv run --no-sync python evals/audio_cover_eval.py         # dev: about 25 min (the references are cached)
uv run --no-sync python evals/audio_cover_eval.py --partition heldout   # once; refuses a second run
uv run --no-sync python scripts/cover_index.py build      # the production index, about 45 min
```
