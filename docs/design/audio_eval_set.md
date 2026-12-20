# Part 2 audio check: the evaluation set

Built on 16 December 2026 by `backend/evals/audio_set_build.py` (plan:
[audio_check_plan.md](audio_check_plan.md), section 3.3; licences:
[audio_licences.md](audio_licences.md)). No model was run to build it: it is downloads, hashes
and metadata, plus the synthetic items of section 4, for which Basic Pitch (a small note
transcription model, ONNX, CPU) ran once over 48 stretches of 60 s. The freeze file is written
(section 1) but **only counts once it is committed** with the files it hashes; nothing below is
a result about any stage.

## 1. What is in it

1,425 items (1,132 real, **293 synthetic**), 2.14 GB of audio, 5,888 cases, seed 0. Every real
item has a CC0, Public Domain Mark or CC BY license (CC-BY 4.0: 852, 3.0: 160, CC0: 96, PD mark:
3, 2.5: 1; Suno: 132 CC-BY 4.0) and the attribution line is in the manifest; a synthetic item is
"derived from" the licenses of its parents and names them.

| Part | Role | Dev | Held-out | Artists (dev / held-out) |
|---|---|---|---|---|
| FMA, in the collection | reference (positives are made from it) | 35 | 120 | 8 / 27 |
| FMA, in the collection | distractor (makes the collection bigger) | 100 | 241 | 10 / 24 |
| FMA, not in the collection | query (negatives; 8 are another album of a reference artist) | 177 | 327 | 34 / 56 |
| Suno CC BY | query (AI side of stage F) | 35 | 97 | one creator |
| **Synthetic** (section 4) | query: 48 covers, 105 remixes, 140 partly-AI tracks | 82 | 211 | the parents' |

- **Collection: 496 tracks** (155 references + 341 distractors); the old collection had 28.
  The "about 1,000" rung of the plan is **not reached**: the three shards hold 1,627 usable
  tracks from 158 artists, and negatives must come from artists that are not in the collection.
  It comes with build step 2 (more shards of the pack).
- **Human tracks for stage F: 688 held-out (105 artists) and 312 dev (52 artists).** Held-out
  genres: Rock 134, Hip-Hop 117, Experimental 116, Instrumental 80, Folk 76, Electronic 68,
  Classical 32, Pop 27, International 23, none 12.
- **AI tracks: 97 held-out, 35 dev**, by generator version (held-out): v5.5 38, v5 36, v4 9,
  v4.5-all 7, v3.5 7 (dev adds v2: 2).
- **Cases** (dev / held-out): exact copies 105 / 360 (3 per reference), altered copies 525 /
  1,800 (15 per reference), mixed 70 / 240, splice 35 / 120, negatives 177 / 319, same-artist
  negatives 0 / 8, `f_ai` 35 / 97, `f_ai_codec` 70 / 194, `f_human` 312 / 688, `f_human_codec`
  150 / 150, **synthetic:** `cover_synth` 12 / 36, `remix_synth` 30 / 75, `partly_ai_synth` 80 /
  200 (original and `pack_like`).
- **Frozen:** `data/audio_eval/FREEZE.json` (SHA-256 of the manifest, case list, bars, the
  code, and one digest over the hashes of all audio). `verify --audio` re-read every file: none
  changed. **No stage has been run on any of it.**

## 2. How it is built

- **Sources** (all with a per-track license, only CC0, Public Domain Mark and CC BY):
  the FMA commercial pack (three of its 13 shards: 0, 5 and 10, at the pinned dataset
  revision), ccMixter pairs, and CC BY Suno tracks. Section 3 of audio_licences.md says what was
  left out and why (SONICS, the Udio dataset).
- **FMA.** Every pack track is joined to FMA's own metadata (`fma_metadata.zip`, CC BY 4.0:
  artist id, album id, genre tags, license text). A track is dropped if: its pack label is not
  CC0, PD or CC BY; it has no title, artist or url; its license text in FMA's metadata
  disagrees with the pack's label (a cross-check of the label, per track); its length is
  outside 60-600 s (an excerpt of a reference must still be a track); it is spoken word; or the
  MP3 is unreadable or over 15 MB. FMA's `genre_top` is empty for over half of the tracks that do
  carry genre tags, so then the most common top-level genre among the tags is used.
- **ccMixter (not in this build, see section 4).** The query API gives, for an upload, the uploads it was made from
  (`sources=`) and those made from it (`remixes=`). Pairs come from those links only. Both files
  must be CC BY or CC0, a single MP3 (stem packs are ambiguous), at most 15 MB, 20-600 s, and
  match ccMixter's own SHA-1. Two kinds: **a cappella parent -> remix** (the voice of the parent
  is inside the child) and **any parent -> remix**. One pair per parent, one per artist.
- **Suno.** `robertbschuette/suno-ai-music-dataset` is the dataset author's own set (CC BY 4.0, made on a Suno Pro
  plan). A deterministic sample per generator version (v5.5 and v5: 50 each; v4.5-all, v4, v3.5:
  10 each; v2: 2), each file checked against the repository's LFS SHA-256.
- **Artists never cross partitions.** The partition (`dev` 33 %, `heldout` 67 %) is a hash of the
  artist id, so it does not move when shards are added. The role of an FMA artist (25 %
  `reference`, 45 % `query`, 30 % `distractor`) is another hash. A `reference` is in the
  collection and positives are made from it; a `distractor` is in the collection only to make
  it bigger; a `query` is not in the collection (negatives, remixes, AI tracks). The Suno tracks
  have one creator, so they are split by track and that is stated in the manifest.
- **Same-artist negatives.** A track of a reference artist from an album that has no reference
  is a query too: the test "same artist, another album".
- **Audio is not committed.** FMA audio stays in the shards under `data/audio_refs/_cache`;
  ccMixter and Suno files under `data/audio_eval/_cache`. The manifest holds each file's SHA-256.

## 3. The cases (`cases.csv`)

One row per question a stage will be asked. Transform names and parameters are in
`audio_set_schema.py` and are frozen with the case list; they are implemented in
`audio_set_transforms.py` (`apply(name, wave, rate, rng, partner)`, which also returns the
ground truth of where each stretch of the result comes from). The 8 kHz low-pass of the first
draft is a 4 kHz low-pass: the pack audio is 16 kHz, so 8 kHz would have changed nothing.

| Kind | Query | Expected | Made from |
|---|---|---|---|
| `exact_copy` | a reference, re-encoded: `mp3_128`, `mp3_64`, `mono_16k` | that reference | FMA references |
| `altered_copy` | the five old transforms of `audio_eval.md` plus pitch +-2 semitones, stretch +-10 %, reverb, 4 kHz low-pass, noise 10 dB, speed +8 %, excerpts of 10 and 5 s | that reference | FMA references |
| `mixed` | the reference at -6 and -12 dB under another track | that reference | FMA reference + a query of the same partition |
| `splice` | 10 s of the reference inside another track | that reference (and the offset) | same |
| `acappella`, `remix` | the remix | its parent (ccMixter's link) | ccMixter pairs |
| `cover_synth` | **synthetic** cover: notes of the reference re-played on another instrument | that reference | section 4 |
| `remix_synth` | **synthetic** remix: cut-ups of the reference, with tempo or key change, or under another track | that reference (and the offsets) | section 4 |
| `partly_ai_synth` | **synthetic** partly-AI track: Suno audio inside a human track; original and `pack_like` | `ai_part` | section 4 |
| `negative` | a track that is not in the collection | `none` | FMA queries, stratified by genre |
| `negative_same_artist` | another album of a reference artist | `none` | FMA queries |
| `f_ai`, `f_ai_codec` | a Suno track: original, MP3 128, `pack_like` (mono, 16 kHz, MP3 24 kbps) | `ai` | Suno CC BY, per generator version |
| `f_human`, `f_human_codec` | any FMA track, as it is / re-encoded to MP3 128 | `human` | the whole set; the codec variant for 150 per partition |

## 4. Synthetic items: made by code, **not real covers, remixes or AI-assisted songs**

The licensed sources have no covers, no remixes (ccMixter refuses the downloads) and no partly-AI
tracks, so the three classes are made from tracks that are already in the set. That is allowed by
their licenses (CC0, PD, CC BY: adaptation with attribution; each synthetic item's license reads
"derived from ..." and its attribution names the parents) and the audio stays git-ignored. They
are marked everywhere: source `synthetic`, id `syn-*`, case kinds ending in `_synth`, a
`marking` text in the manifest, and every report must say "synthetic". They are never in the
collection and never a negative or a human track of stage F. Partition and artist are those of
the parent (so no artist crosses partitions). Code: `audio_set_synthetic.py` (remixes, partly-AI,
choice of parents), `audio_set_render.py` (covers), `audio_set_io.py` (reads parents, writes
16 kHz mono FLAC), `audio_set_transforms.py`, and `audio_set_query.py` (the audio of one case:
the transform with a random generator seeded by the case id, and the ground-truth spans that a
stage's offsets are checked against). All of it is hashed into the freeze file, which was written
again after `audio_set_query.py` was added, before any stage was run on the held-out partition.

| Kind | Items (dev / held-out) | How it is made | What it can test | What it is not |
|---|---|---|---|---|
| cover | 48 (12 / 36; 22 held-out artists), 12 per variant | 60 s stretch of a reference; Basic Pitch note events (ONNX, default thresholds); re-played by our own additive synthesizer. Variants: `organ` (same key and tempo), `pluck_up2` (+2 semitones), `square_slow` (tempo x0.9), `bell_down3_fast` (-3 semitones, x1.1) | D and E (melody and harmony survive: the chroma of the result matches the original at 0.93-0.97 on a spot check); B must **not** match it | a human cover: no new arrangement, no rhythm section, no singer, 48 to 1,029 notes per stretch; an easier case than a real cover |
| remix | 105 (30 / 75), 35 parents x 3 variants | 4 cuts of 12 s, one per quarter of the parent, in random order, 50 ms crossfades. `cutup`: as is. `cutup_tempo`: each cut stretched x0.92 / x1.08 and shifted -1 / +1 semitone (librosa). `cutup_mix`: the cut-up at -6 dB under another human track (same partition, other artist) | B's time offsets; B's limit under tempo and key change; stage C | a remix: no new drums, bass or vocals, no arrangement |
| partly-AI | 140 (40 / 100), 35 human tracks x 4 variants | a 60 s stretch of a human FMA track and one of a Suno track of the same partition, both at -20 dBFS RMS. `section25`, `section50`, `section75`: that share of the 60 s is replaced by Suno audio (50 ms crossfade); `layer_m6`: the Suno stretch under the human one at -6 dB. Generators: v5 52, v5.5 44, v4.5-all 24, v4 12, v3.5 8 | F on mixed content; the smallest AI share it detects | how partly-AI songs are made (AI vocals over a human instrumental, or the reverse, at stem level). A swapped section has a seam a window-based detector may use; a layer has none. Which is closer to real use is unknown |

- **Ground truth.** Every item has `segments`: for each stretch, the parent, the start in the
  item, the start in the parent, the length and the time scale. Starts are on whole milliseconds
  (16 samples), so unchanged cuts match their parent sample for sample (checked: correlation
  1.0 at the claimed offsets; stretched cuts are only as exact as their time scale).
- **Deterministic.** Parents and every random value come from (seed, item id). The set was built
  twice: manifest and cases are byte-identical, so the FLAC hashes are too. The audio depends on
  the library versions, which each item records (`tools`: numpy 2.5.5, scipy 1.18.1, librosa
  1.0.1, soundfile 0.14.0, basic-pitch 0.4.0 ONNX, onnxruntime 1.32.0).
- **Size.** 311 MB of FLAC in `data/audio_eval/_cache/synthetic/` (git-ignored with the rest of
  the cache). Basic Pitch took about 2 s per 60 s stretch on the M1 CPU; the whole step about
  3 minutes.
- **What the bars do with them.** Gated: `cutup` for B (and B must not match covers); D's bar on
  synthetic covers, with the caveat above. Reported, not gated: `cutup_tempo`, `cutup_mix`, and
  every partly-AI row (no prior to set a bar from).

## 5. What is not in it (and what that does to the bars)

What the set cannot show, in the order it matters:

1. **Few artists.** 157 FMA artists in the set, 27 with held-out references and 56 with held-out
   negatives (the shards are clustered by artist: one artist has 30 tracks in the set). Tracks of
   one artist are not independent, so every interval is bootstrapped **over artists**, and a
   class that depends on few artists (same-artist negatives: 8 in total, all held-out) is only
   reported, not gated.
2. **False-alarm bars at 1 %, not 0.1 %.** With 327 held-out negatives, zero false alarms
   bound the rate at about 0.9 % (95 %, rule of three); 0.1 % needs about 3,000 (the whole pack,
   step 2). Stage F's false-positive bar is within reach: zero errors on 688 human tracks bound
   the rate at 0.44 %, but those come from only 105 artists.
3. **Stage F is confounded by the audio format** (measured: [audio_detector.md](../evaluation/audio_detector.md)). Measured on the files: the pack's human
   tracks are MP3, **16 kHz, mono, 24 kbps** (40 of 40 checked); the Suno files are **48 kHz,
   stereo, about 190 kbps** (132 of 132). A detector could separate them by bandwidth or bitrate
   alone. So every AI track has a `pack_like` variant (mono, 16 kHz, MP3 24 kbps) and **the gate
   of the F bars is that row** against the human tracks as they are; the original-quality row
   is shown with this warning. The human tracks get only a heavier codec (MP3 128) as a
   robustness row.
4. **AI side: one generator family, one creator.** Suno only (v2 to v5.5), no Udio or open
   models: the Udio dataset's audio rights are not cleared and SONICS is NC. The Suno tracks are
   split by track, not by artist, and come from one person's prompts (genres curated; by the author's description 70 % aimed at
   "refined" genres), so they are not a sample of what people upload. Older versions
   have 7 to 9 held-out tracks each: reported, never gated. **Real partly-AI tracks** (human
   vocals over an AI instrumental, the case the plan calls unclear) are not in the set; the
   synthetic mixes of section 4 stand in for them and are not the same thing.
5. **No ccMixter pairs.** The API names parents and remixes with their licenses, but ccMixter
   answers **HTTP 403 to every file download** of this client. That is a refusal and was not
   worked around (no other client name or referer). The code (`audio_set_ccmixter.py`) is
   complete and off by default. So the classes `acappella` and `remix` are empty, and the
   "reused vocals" evidence that stage C and stage E are measured against does not exist yet;
   class 5 is covered only by the synthetic `mixed`, `splice` and `remix_synth` cases.
6. **No real cover pairs** (the 48 synthetic covers of section 4 are re-played melodies, not
   performances). The only source with a license per recording that was found (Musopen on
   the Internet Archive) has one recording per work, and 28 of its 34 items carry no license
   field; Wikimedia Commons could not be searched (its search service answered "too busy" on
   every attempt that day). Stage D's bar (60 % on covers) is therefore measured on synthetic
   covers only, which says nothing certain about real ones, and the pop-cover case stays
   without licensed data (as the plan said).
7. **No "different master" class.** The pack has one file per track (the 16 kHz decode of FMA's
   MP3); there is no second recording of the same file to test against.
8. **Collection of 496, not 1,000** (see above), so the G (CLAP) bands cannot yet be re-derived
   at the size the plan wants.
9. **Genres are labels, not measurements.** "Same genre" is FMA's top-level genre (from its own
   field, or the most common one among the track's genre tags when that is empty); tempo and key
   are not available for this pack. Hard negatives chosen by the models' own similarity are
   computed at evaluation time and reported as a separate row, as in `audio_eval.md`.
10. **Stage A (AcoustID) is tested by this set only conditionally.** The frozen bar names a local
    set of released tracks that is not in this repository. The FMA tracks here are mostly not in
    AcoustID (46 % of the held-out references, 26 % on dev), so the evaluation counts a case only
    where the clean track is known (13 artists on held-out, 2 on dev):
    [audio_acoustid.md](../evaluation/audio_acoustid.md). The bar itself is not judged.

## 6. Rebuild and check

```bash
cd backend
uv sync --extra audio-build --extra audio-synth
uv pip install --no-deps basic-pitch==0.4.0   # not in the lock: it asks for TensorFlow
# the shards 0, 5, 10 of the pack and fma_metadata.zip must be in their caches (see the docstring)
uv run python evals/audio_set_build.py          # about 6 minutes, network, disk, Basic Pitch
# only the synthetic items again (the real ones stay as in manifest.json):
uv run python evals/audio_set_build.py --synthetic-only
uv run python evals/audio_set_freeze.py freeze  # writes data/audio_eval/FREEZE.json
uv run python evals/audio_set_freeze.py verify --audio
```

`verify` fails if the manifest, the case list, the bars, the code that made them or any audio
file changed since the freeze. A stage run on the held-out partition is only valid if it passes.
