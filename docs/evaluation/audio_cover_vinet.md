# Stage D v2: a neural cover model (Discogs-VINet) against Essentia

Measured on 20 December 2026, Apple M4 (32 GB), CPU, no LLM, on the frozen audio eval set with
the **same cases, collection and rule** as stage D ([audio_cover.md](audio_cover.md)), so the
numbers sit side by side. Code: `audio/vinet.py`, `audio/vendor/vinet/` (vendored, inference only),
`evals/audio_vinet_eval.py`. Result of the one held-out run:
`backend/data/audio_eval/heldout_runs/cover_vinet.json` (every score of every case).

**Result: not shipped.** On the 36 held-out synthetic covers VINet finds 6 (17 %) at 5 false
alarms in 327 negatives (1.5 %). Bar D (TPR >= 60 % at <= 1 % false alarms) is missed by far, and
Essentia's stage D does much better on the same cases. Nothing in the product changes: stage D
stays Essentia, off by default, with its own numbers.

## 1. The model

- **Discogs-VINet**, the MIREX 2024 checkpoint (`Discogs-VINet-MIREX-full_set`, 2nd in MIREX
  2024 cover song identification), from https://github.com/raraz15/Discogs-VINet at commit
  `7975d06`. Code and weights MIT. **Trained on Discogs-VI-YT, audio from YouTube**, so it is
  treated as non-commercial, like stage D (`AUDIO_NONCOMMERCIAL`).
- **The checkpoint is a pickle.** It is downloaded only from the pinned commit; its git blob hash
  was checked against the repository (`38d3439`), its SHA-256 is pinned in `audio/constants.py`
  and checked before every load, and it is read with `torch.load(weights_only=True)` (it loads:
  plain tensors and numbers). The network is vendored (`CQTNet`, only the options of this
  checkpoint) and the state dict loads **strictly**.
- **Features as upstream's inference code:** mono at 22.05 kHz (soxr), CQT with librosa (hop 512,
  84 bins, 12 per octave), magnitude, a float16 round trip, zero-padding to 7,600 frames when
  shorter, 20 frames averaged, scaled to [0, 1]. One 512-d unit vector per input.
- **Sanity check of the pipeline (dev, 12 references among 135):** a 60 s excerpt of a reference,
  the same reference two semitones up, and the whole track each found the right reference first,
  12 of 12 each. So the model and the features work, and it is key-invariant.
- About 2 s per 60 s of audio on CPU; 0.22 s per query against cached reference embeddings.

## 2. Protocol

As stage D: the partition's collection (135 references on dev, 361 held-out), the synthetic covers
(12 dev, 36 held-out: Basic Pitch notes of a 60 s stretch replayed by an additive synthesizer, in
four variants) and the negatives (177 dev, 327 held-out). A cover is found when its parent is the
top reference and its score is above the limit; the limit is the score that at most 1 % of the
negatives exceed. Four ways were tried on dev: `track` (cosine of two track embeddings), `chunk`
(the best cosine over 60 s chunks of the reference, every 30 s), each raw or as z against the
other references (as D). **The way (`chunk_z`) and its limit (4.2953) were fixed on dev in
`audio/constants.py` before the one held-out run**, which used them unchanged.

## 3. Results

Dev (12 covers, 177 negatives):

| Way | Covers found | Parent first | Median rank | False alarms |
|---|---|---|---|---|
| VINet `track` | 0 | 2 | 13.5 | 1 |
| VINet `chunk` | 0 | 3 | 12 | 1 |
| VINet `track_z` | 0 | 2 | 13.5 | 1 |
| VINet `chunk_z` (chosen) | 1 | 3 | 12 | 1 |
| Essentia D (for comparison) | 5 | 6 | 1.5 | 1 |

Held-out (36 covers, 327 negatives), once:

| | Covers found (95 % over artists) | Parent first | Median rank | False alarms | "High" on a negative |
|---|---|---|---|---|---|
| **VINet `chunk_z`**, dev limit | **6 (17 %, 6 to 28 %)** | 12 | 5 | **5 (1.5 %)** | 0 |
| Essentia D, dev limit ([audio_cover.md](audio_cover.md)) | 25 (69 %) | 30 | 1 | 18 (5.5 %) | 1 |

- **At equal false alarms Essentia stays far ahead.** VINet at 3 of 327 false alarms finds 4 of
  36, at 18 of 327 it finds 7. Essentia at 3 of 327 finds 23 of 36 (its own held-out limit).
- By variant (VINet): `organ` 2 of 9, `pluck_up2` 2, `square_slow` 2, `bell_down3_fast` 0.
- **Why, in all likelihood:** the synthetic covers keep the notes and lose everything else (the
  timbre, the drums, the voice, the production). That is what a chroma method compares and what a
  model trained on real covers has never seen: Discogs-VI covers are performances by people. VINet
  recognises the same recording, even transposed (section 1), but not a synthesizer replay of its
  notes. **This test cannot say how VINet does on real covers**, which is what it was made for;
  the set has no real covers (ccMixter refuses the downloads, the cover benchmarks are commercial
  audio).

## 4. What follows

- Stage D stays as it is (Essentia, off by default, the bands of [audio_cover.md](audio_cover.md)).
  "Recalibrate" applies only to a model that ships; VINet does not.
- `audio/vinet.py` and the vendored network stay for the evaluation (and a later test on real
  covers); no stage calls them, the worker does not offer them, and nothing downloads the
  checkpoint unless the evaluation runs.
- A fair test of VINet needs real covers with a known original under a usable license (permission
  from ccMixter, or a licensed cover set). Until then the synthetic set measures something closer
  to Essentia's strength than to VINet's.

## 5. Reproduce

```bash
cd backend
uv run --no-sync python evals/audio_vinet_eval.py                     # dev, about 10 min
uv run --no-sync python evals/audio_vinet_eval.py --partition heldout   # refused: ran once
```
