# Audio similarity evaluation (P7.5a)

> These bands hold for the **28 references of full mode**. Stage G of the audio check searches
> the 496 tracks of the landmark index, where the same score separates much worse (AUC 0.79) and
> has no bands: [audio_style.md](audio_style.md).

Question: how well does the **top-1 score** (centered cosine to the most similar reference) separate
altered copies of a reference song from tracks that are not in the collection, and where can the
score bands be set? Measured, not guessed: `backend/evals/audio_eval.py`, raw rows in
`backend/evals/results/audio_eval.csv`.

## Setup

- **Model and collection:** `laion/clap-htsat-unfused` (pinned), the 28 references with a verified
  license (`docs/evaluation/audio_spike.md`, Step 31). Every input goes through the API path
  (`validate_upload` + `find_similar`), against a throwaway Chroma directory. No LLM.
- **Positives, 130 altered copies** of the 28 references, made from the reference audio with fixed
  seeds (WAV unless noted): speed +5 % / −5 % (alternating by reference; tempo and pitch change
  together), EQ (band-pass, bass cut at 150-300 Hz, treble cut at 3.5-5.5 kHz), white noise at 20 dB
  SNR, a 30 s excerpt from a later part of the song, an MP3 re-encode (44.1 kHz, 128 kbps; soundfile
  can write MP3).
- **Negatives, 47 tracks, none in the collection:** the 15 held-out tracks (chosen in Step 31 as the
  songs most similar to a reference, so **hard negatives by construction**), the 2 references whose
  license page could not be verified, and 30 more tracks of the same FMA shard by artists that are
  not in the manifest (one track per artist, random).
- **Rejected by validation, not scored (8 inputs):** two references are longer than the 600 s limit
  (890 s and 3,016 s), so only their excerpt copy could be uploaded; their other copies came back
  `too_large` / `too_long`. Two references are shorter than 40 s and have no excerpt copy.
- Apple M1, CPU. Per input (validation, decoding, embedding, search): median 0.90 s warm, max 1.5 s.
- The API returns scores with two decimals, so the scores here have a resolution of 0.01.

## Results

| Transform | Copies | Top-1 is the right reference | Score min / median / max | AUC vs. all negatives |
|---|---|---|---|---|
| speed ±5 % | 26 | 26/26 | 0.86 / 0.96 / 0.99 | 0.998 |
| EQ | 26 | 26/26 | 0.67 / 0.89 / 0.98 | 0.915 |
| noise 20 dB | 26 | 26/26 | 0.53 / 0.77 / 0.92 | 0.721 |
| 30 s excerpt | 26 | 26/26 | 0.56 / 0.90 / 0.99 | 0.889 |
| MP3 re-encode | 26 | 26/26 | 0.88 / 0.99 / 1.00 | 1.000 |
| **all copies** | **130** | **130/130 (100 %)** | **0.53 / 0.92 / 1.00** | **0.905** |

| Negatives | n | Score min / median / max | AUC of all copies against the group |
|---|---|---|---|
| held-out (hard) | 15 | 0.69 / 0.79 / 0.88 | 0.785 |
| other FMA tracks | 30 | 0.35 / 0.55 / 0.76 | 0.958 |
| no verified license | 2 | 0.53 / 0.53 / 0.53 | 0.996 |
| **all negatives** | **47** | **0.35 / 0.63 / 0.88** | **0.905** |

![Top-1 score per group, with the band limits](images/audio_scores.png)

- **Identification is solved, detection is not.** Every copy, even the weakest, finds its source as
  top-1 (130/130). But the absolute score only separates well against random songs (AUC 0.96) and
  badly against songs that sound alike (AUC 0.79 for the held-out tracks). A different piano piece
  by someone else reaches 0.88, a 20 dB-noise copy of a song falls to 0.53.
- Speed and MP3 changes barely move the score. Noise and EQ do: they pull copies out of the
  top range.
- A short excerpt of a very long song scores low (3,016 s song, 30 s excerpt: 0.56): the stored
  vector averages up to 12 windows over the whole song, the excerpt only covers a few.

## Bands

Taken from the data as specified: **high** = above the highest negative, **low** = below the lowest
positive, **medium** = the overlap zone between them.

| Band | Limit | Copies (130) | Negatives (47) | of which held-out (15) |
|---|---|---|---|---|
| high | score > 0.88 | 78 (60 %) | 0 | 0 |
| medium | 0.53 ≤ score ≤ 0.88 | 52 (40 %) | 35 (74 %) | 15 |
| low | score < 0.53 | 0 | 12 (26 %) | 0 |

Copies per band: speed 24 high / 2 medium, EQ 13 / 13, noise 1 / 25, excerpt 15 / 11, MP3 25 / 1
(none low). **The data do not support clean bands:** the groups overlap between 0.53 and 0.88, and
that zone holds 40 % of the copies and almost three quarters of the negatives, including every
held-out track. The limits are also the extremes of small samples (the lowest of 130 copies, the
highest of 47 negatives; the lowest copy is one noise copy at exactly 0.53, the highest negative one
held-out track at exactly 0.88), so they move with every new sample.

**Stability check** (limits set from a random half of the references and negatives, applied to the
other half, 200 splits; copies of one reference stay together): on unseen data 64 % of the copies
land in *high*, 1.4 % in *low* (missed), 33 % of the negatives in *low*, and **4.4 % of the
negatives in *high*** (false alarms). So "no negative above 0.88" is a property of this sample, not
a guarantee; a few percent of unrelated tracks may exceed it.

### What is defensible

1. Keep three bands with the measured limits, **low < 0.53, high > 0.88**, and word them as hints
   about the listed reference, never as a verdict about the upload:
   - high: "very close to <reference>" (60 % of altered copies, no negative here);
   - medium: "some resemblance" with no claim either way, because copies and different songs mix here;
   - low: "no notable similarity to the listed references", not "safe": none of the tested
     copies fell below it, but stronger alterations were not tested.
2. Always show the nearest reference with license and URL next to the band; its identity was right
   in 130/130 copies, which the number alone cannot promise for medium scores.
3. Do not add a pass/fail threshold. If a rounder limit is wanted, `high > 0.90` still holds 70 of
   130 copies and no negative, and leaves 0.02 of room above the highest held-out track.
4. Post hoc, not part of the script: the gap between the top-1 and top-2 score separates only
   slightly better (AUC 0.924 vs. 0.905) and its high band is smaller (59 copies, no negative above a
   gap of 0.44), so it was not adopted.

## Limits

- **Small and correlated:** 28 references (the five copies of one reference are not independent),
  47 negatives, one dataset shard of one repackaged FMA pack, one run, one seed. No confidence
  intervals; read the percentages as rough.
- **"Same recording, altered" only.** Copies come from the same decoded 16 kHz MP3 that the reference
  vector was computed from, so this is easier than a copy made from another master, and it says
  nothing about covers, remixes, samples inside a new song or a similar composition. The MP3 copy
  is a second MP3 generation of the pack's MP3.
- **CLAP measures style and timbre, not identity.** Negatives of the same style (the held-out
  piano pieces) reach 0.88. FMA is mostly independent music, so major-label genres, vocals and
  mastering styles outside it are untested.
- **Mild alterations:** speed ±5 % only, one EQ shape, white noise at one level, no pitch shift
  without tempo change, no time stretch, no reverb, no mixing with other music. The noise copies
  already fall to 0.53-0.6, so stronger changes will go lower, and the *low* band says nothing
  about them.
- Hard negatives are over-represented (15 of 47) and chosen by the model's own similarity; the
  random ones (30) are easy. A real mix of uploads would put fewer negatives near the top.
- Scores have two decimals; the reference collection, model revision and seeds are fixed, but
  floating point on another CPU may change the last digit. Linux timings were not measured.

## Reproduce

```bash
cd backend
uv run --extra audio --extra audio-build --extra audio-eval python evals/audio_eval.py
```

It needs the cached FMA shard from `scripts/build_audio_refs.py` (git-ignored, about 5 minutes on an
M1). It writes `evals/results/audio_eval.csv` and `docs/evaluation/images/audio_scores.png` and
prints the tables above. No audio is written to disk or committed. The helper math is covered by
`tests/audio/test_audio_eval_metrics.py` and `tests/audio/test_audio_eval_transforms.py`.
