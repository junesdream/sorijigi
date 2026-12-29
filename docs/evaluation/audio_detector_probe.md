# AI detection v2: a linear probe on CLAP embeddings, at full bandwidth

Measured on 20 December 2026, Apple M4 (32 GB), CPU, no LLM. Code: `evals/audio_probe_data.py`
(data), `evals/audio_probe_eval.py` (features, dev, held-out), `evals/probe_stats.py` (fitting
and statistics). Result of the one held-out run: `backend/data/audio_eval/heldout_runs/probe.json`
(every score). Stage F as it ships: [audio_detector.md](audio_detector.md).

**Result: not shipped.** The probe separates full-quality Suno tracks from full-quality human
clips very well (held-out AUC 0.996) and keeps its false-positive bar (1 of 667 human clips,
upper bound 0.71 %). But at that threshold it finds 34 of 38 v5.5 tracks (89.5 %) and **24 of 36
v5 tracks (67 %)**; the bar asks for 90 % of both. Trained without v5.5, it finds 37 % of v5.5 on
dev: it does not carry over to a generator version it has not seen. Stage F stays as it is.

## 1. Why a v2

Stage F (SONICS) was measured on the frozen set, whose human tracks are 16 kHz MP3s at 24 kbps
while the Suno tracks are 48 kHz at about 190 kbps. Format-matched it does not work (AUC 0.56),
and whether a detector works at full quality could not be measured: there were no full-quality
human tracks with a usable license.

## 2. Data

- **Human, full quality:** FMA's `fma_small.zip` (8,000 clips of 30 s in their original MP3
  quality, Defferrard et al.; SHA-1 checked against the one published in the FMA README). Only
  clips whose license in FMA's own metadata is CC BY, CC0 or public domain: **1,043 of 8,000**
  (no NC, ND or SA). Split by artist with the frozen set's rule (`partition_of`): 376 dev, 667
  held-out (74 and 138 artists; 931 CC BY, 58 public domain, 54 CC0). Genres: FMA's eight
  balanced top genres.
- **AI:** the Suno CC BY dataset of the frozen set (same repository, pinned revision, LFS hashes
  checked). **Training:** the 673 tracks the frozen set did not take (v5.5 and v5 only; the older
  versions were all in the frozen set) plus its 35 dev tracks. **Test:** its 97 held-out tracks,
  untouched (v5.5 38, v5 36, v4 9, v3.5 7, v4.5 7).
- **Every input is a 30 s clip** (FMA's length; a Suno track is cut at a seeded place in its
  middle 80 %) in two formats: `orig` (as the file is) and `matched` (both sides mono, 44.1 kHz,
  MP3 128 kbps; the headline).

## 3. Method

- **Features:** the CLAP embedding of the app (`audio/embed.py`, three 10 s windows, 512-d).
  MERT was not tried: its model needs `trust_remote_code` (code from the model repository runs
  at load time), which this project does not allow.
- **Probe:** logistic regression on the standardized embedding, balanced class weights.
- **Dev:** C chosen by grouped 5-fold cross-validation (human clips grouped by artist; C = 10, the
  AUCs of all five C were within 0.01). Threshold: the lowest score at which at most 0.5 % of the
  out-of-fold human scores are flagged (stage F's rule). **Held out by generator:** trained
  without one version and tested on it. Both were fixed before the held-out run, which ran once.
- **Bars:** stage F's (`evals/audio_set_bars.py`): false positives <= 0.5 % with a one-sided 95 %
  upper bound under 2 %, and at least 90 % of v5.5 and of v5 found.

## 4. Results

Held-out, once (667 human clips of 138 artists, 97 Suno tracks):

| Row | AUC | Human flagged | v5.5 | v5 | v4 | v3.5 | v4.5 |
|---|---|---|---|---|---|---|---|
| **probe, `matched`** | **0.996** | **1 (0.15 %; upper 0.71 %)** | **34/38 (89.5 %)** | **24/36 (67 %)** | 6/9 | 5/7 | 0/7 |
| probe, `orig` | 0.996 | 1 | 34/38 | 23/36 | 6/9 | 5/7 | 0/7 |
| SONICS at 0.78 (see below) | 0.67 | 621 (93 %) | 37/38 | 33/36 | | | |

The one flagged human clip is Hip-Hop (1 of 162); no other genre had one. Bars: false positives
**met**, detection **missed** (v5 by 23 points, v5.5 by one track).

Dev, held out by generator (out-of-fold, `matched`):

| Trained on | v5.5 found | v5 found | human flagged |
|---|---|---|---|
| everything | 356/389 (92 %) | 243/310 (78 %) | 1/376 |
| without v5 | 388/389 | 235/310 (76 %) | 1/376 |
| **without v5.5** | **145/389 (37 %)** | 105/310 | 1/376 |

## 5. How far to trust this

- **SONICS cannot be compared on these clips.** Its recipe zero-pads a 30 s clip to its 120 s
  input, and then it scores almost everything as synthetic (median human clip 0.95, 93 % flagged).
  That is a property of the padding, not a finding about full-quality audio; its measured numbers
  remain those of [audio_detector.md](audio_detector.md).
- **One creator.** Every Suno track, training and test, was made by the same person. The probe
  may partly learn that person's genres and prompts rather than "made by Suno": the test tracks
  share them. The real-world detection rate is likely lower than measured, not higher.
- **New versions are not covered.** Without v5.5 in training it finds about a third of v5.5. A
  detector of this kind has to be retrained for every generator version, and nothing else (Udio,
  other vendors) was available under a license that allows this use.
- **30 s clips.** Full tracks were not tested; FMA's full-quality human audio is clips only.
- **The format confound is gone for this probe:** CLAP barely changes under the matched MP3 re-encode
  (cosine 0.99999 between `orig` and `matched` embeddings) and both rows give the same result.
  Whether the probe uses bandwidth was not tested beyond that (both sides are full-band here).

## 6. What follows

- Stage F is unchanged (SONICS, owner only, off by default, its measured rates on the card).
- The probe's numbers are close on v5.5 and far on v5. More training tracks from more creators and
  versions would be the next step; with one creator, a better number would not be a more
  trustworthy one.

## 7. Reproduce

```bash
cd backend
uv run --no-sync python evals/audio_probe_data.py suno   # 673 tracks, hash-checked
uv run --no-sync python evals/audio_probe_data.py fma    # needs fma_small.zip in the cache
uv run --no-sync python evals/audio_probe_eval.py features   # about 1 hour, CPU
uv run --no-sync python evals/audio_probe_eval.py dev
uv run --no-sync python evals/audio_probe_eval.py heldout    # refused: ran once
```
