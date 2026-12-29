# Stage G (CLAP style) against the 496 tracks of the landmark index

Measured on 20 December 2026 on the dev partition of the frozen audio eval set
([audio_eval_set.md](../design/audio_eval_set.md)), Apple M4 (32 GB), CPU, no LLM.
Code: `backend/scripts/style_refs.py` (the set), `backend/evals/audio_style_eval.py` (the
measurement), `audio/bands.py` and `STYLE_BAND_LIMITS` in `audio/constants.py` (the outcome).
Raw rows: `backend/data/audio_eval/_cache/style_dev_496.json` (git-ignored, rebuilt by the script).

## 1. Why

Stage G searched the 28 references of full mode (`data/audio_refs`, [audio_eval.md](audio_eval.md))
while stage B searched 496 tracks, so the two stages spoke about different songs. Now G searches
the same tracks as B: `data/audio_style` holds the CLAP embedding of every track of the landmark
index (title, artist, license and link from its `references.json`; licenses checked against FMA's
own metadata when the eval set was built, `license_check: fma_metadata`). Full mode keeps its 28
references and their bands unchanged. If `data/audio_style` is missing, G falls back to them.

## 2. What was measured

- The set: 496 references (the dev and held-out collections together, the production index of
  that day; the
  held-out tracks only act as more distractors here).
- Cases: every dev copy of a dev reference (35 references, 18 transforms each: 630) and the 177
  dev negatives (tracks in no collection), through the app's embedding (`embed_waveform`) and
  the centered cosine of `audio/similarity.py`, scores rounded to the two decimals shown.
- Bar G (`evals/audio_set_bars.py`, fixed before any held-out run): **AUC of the top-1 score,
  copies against negatives, >= 0.90 at the size shown to users; otherwise no band, only the
  nearest references.**

## 3. Result: the bar is missed, so G has no bands at this size

| | |
|---|---|
| AUC, all 630 copies against the 177 negatives | **0.79** (bar 0.90) |
| AUC, the six transforms of the old 28-reference protocol (speed +-5 %, EQ, noise 20 dB, 30 s excerpt, MP3 128) | 0.87 |
| AUC, exact copies (MP3 128/64, 16 kHz mono) | 1.00 |
| Negatives: median / 90th percentile / max of the top-1 score | 0.76 / 0.88 / 0.98 |
| Negatives at or above 0.90 (full mode's "high") | 13 of 177 |
| Negatives below 0.50 (full mode's "low") | 1 of 177 |
| The right reference first (identification), per transform | 1.00 for copies, EQ, low-pass, reverb, speed; 0.74-0.91 for excerpts, pitch, stretch and noise at 20 dB; 0.40 for noise at 10 dB |

- **Identification still works, detection does not.** For most altered copies the right song is
  still the nearest one. But a random unrelated song now finds *some* reference above 0.76 half
  of the time: with 496 songs to choose from, there is nearly always one that sounds alike. With
  full mode's limits, most unrelated songs would read "medium" and 7 % "high".
- **The highest "unrelated" scores are the same pianist.** The five best negatives (0.97 to
  0.98) are solo piano pieces by one FMA artist whose other pieces are references. CLAP measures
  how a recording sounds (instrument, room, playing), so another piece by the same player is as
  close as a copy. That is a style model working as designed, and it is why the score cannot be
  a copy signal.

**Decision (the bar's own consequence):** `STYLE_BAND_LIMITS = None`. Stage G lists the three
nearest references with title, artist, license and link, and one sentence under the list says
that with this many references a shared style scores like a copy, so no strength is shown. The
hits have `band: null`; the summary line of the card counts only banded hints, so G never makes
the headline. If a later set passes the bar on dev, measured limits go into `STYLE_BAND_LIMITS`
and the held-out run (`--partition heldout`, once per set) confirms them.

## 3b. The whole pack (5,825 references), same protocol

Stage G now searches the production set: the CLAP embeddings of the whole audited pack (the same
5,825 tracks as stage B, [audio_landmark_index.md](audio_landmark_index.md) section 6).
`data/audio_style` holds them (6 MB of float16 plus the manifest).

| | 496 references | **5,825 references** |
|---|---|---|
| AUC, all copies against the negatives | 0.79 | **0.69** |
| negatives: median / max of the top-1 score | 0.76 / 0.98 | 0.85 / 0.99 |
| right reference first: noise 20 dB / 10 s excerpt / pitch -2 | 0.86 / 0.80 / 0.74 | 0.51 / 0.63 / 0.51 |
| right reference first: copies, EQ, speed, reverb | 1.00 | 0.97-1.00 |

With twelve times more references an unrelated song comes closer still, and an altered copy is
more often beaten by some other song. **Still no bands**; the list of nearest references stays.

## 4. Limits

- Dev only: no held-out run was made, because nothing is shipped that a held-out number would
  confirm (no limit, no band).
- 35 references and 177 negatives: the AUC has an error of a few points; 0.79 against 0.90 is
  not close.
- The 496 tracks come from three of the 13 shards of the FMA commercial pack, which are clustered
  by artist; section 3b is the whole audited pack.

## 5. Reproduce

```bash
cd backend
uv run --no-sync python scripts/style_refs.py build          # about 10 min, CPU
uv run --no-sync python -m music_rights_agent.audio.refs --style
uv run --no-sync python evals/audio_style_eval.py            # about 15 min, CPU
```
