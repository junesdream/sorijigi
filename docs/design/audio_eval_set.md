# Part 2 audio check: the evaluation set

Built on 16 December 2026 by `backend/evals/audio_set_build.py` (plan:
[audio_check_plan.md](audio_check_plan.md), section 3.3; licences:
[audio_licences.md](audio_licences.md)). No model was run to build it: it is downloads, hashes
and metadata. The freeze file is written (section 1) but **only counts once it is committed**
with the files it hashes; nothing below is a result about any stage.

## 1. What is in it

1,132 items, 1.83 GB of audio, 5,755 cases, seed 0. Every item has a CC0, Public Domain Mark
or CC BY license (CC-BY 4.0: 852, 3.0: 160, CC0: 96, PD mark: 3, 2.5: 1; Suno: 132 CC-BY 4.0) and
the attribution line is in the manifest.

| Part | Role | Dev | Held-out | Artists (dev / held-out) |
|---|---|---|---|---|
| FMA, in the collection | reference (positives are made from it) | 35 | 120 | 8 / 27 |
| FMA, in the collection | distractor (makes the collection bigger) | 100 | 241 | 10 / 24 |
| FMA, not in the collection | query (negatives; 8 are another album of a reference artist) | 177 | 327 | 34 / 56 |
| Suno CC BY | query (AI side of stage F) | 35 | 97 | one creator |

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
  150 / 150.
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
`audio_set_schema.py` and are frozen with the case list; **their implementation is the first
thing written in build step 3**.

| Kind | Query | Expected | Made from |
|---|---|---|---|
| `exact_copy` | a reference, re-encoded: `mp3_128`, `mp3_64`, `mono_16k` | that reference | FMA references |
| `altered_copy` | the five old transforms of `audio_eval.md` plus pitch +-2 semitones, stretch +-10 %, reverb, 8 kHz low-pass, noise 10 dB, speed +8 %, excerpts of 10 and 5 s | that reference | FMA references |
| `mixed` | the reference at -6 and -12 dB under another track | that reference | FMA reference + a query of the same partition |
| `splice` | 10 s of the reference inside another track | that reference (and the offset) | same |
| `acappella`, `remix` | the remix | its parent (ccMixter's link) | ccMixter pairs |
| `negative` | a track that is not in the collection | `none` | FMA queries, stratified by genre |
| `negative_same_artist` | another album of a reference artist | `none` | FMA queries |
| `f_ai`, `f_ai_codec` | a Suno track: original, MP3 128, `pack_like` (mono, 16 kHz, MP3 24 kbps) | `ai` | Suno CC BY, per generator version |
| `f_human`, `f_human_codec` | any FMA track, as it is / re-encoded to MP3 128 | `human` | the whole set; the codec variant for 150 per partition |

## 4. What is not in it (and what that does to the bars)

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
3. **Stage F is confounded by the audio format.** Measured on the files: the pack's human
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
   have 7 to 9 held-out tracks each: reported, never gated. **Partly-AI tracks** (human vocals
   over an AI instrumental, the case the plan calls unclear) are not in the set.
5. **No ccMixter pairs.** The API names parents and remixes with their licenses, but ccMixter
   answers **HTTP 403 to every file download** of this client. That is a refusal and was not
   worked around (no other client name or referer). The code (`audio_set_ccmixter.py`) is
   complete and off by default. So the classes `acappella` and `remix` are empty, and the
   "reused vocals" evidence that stage C and stage E are measured against does not exist yet;
   class 5 is covered only by the synthetic `mixed` and `splice` cases.
6. **No cover pairs.** The only source with a license per recording that was found (Musopen on
   the Internet Archive) has one recording per work, and 28 of its 34 items carry no license
   field; Wikimedia Commons could not be searched (its search service answered "too busy" on
   every attempt that day). Stage D's bar (60 % on covers) therefore cannot be measured, and
   the pop-cover case stays without licensed data (as the plan said).
7. **No "different master" class.** The pack has one file per track (the 16 kHz decode of FMA's
   MP3); there is no second recording of the same file to test against.
8. **Collection of 496, not 1,000** (see above), so the G (CLAP) bands cannot yet be re-derived
   at the size the plan wants.
9. **Genres are labels, not measurements.** "Same genre" is FMA's top-level genre (from its own
   field, or the most common one among the track's genre tags when that is empty); tempo and key
   are not available for this pack. Hard negatives chosen by the models' own similarity are
   computed at evaluation time and reported as a separate row, as in `audio_eval.md`.
10. **Stage A (AcoustID) is not tested by this set.** It needs released commercial tracks; the
    plan keeps that as a local set of the developer's own files, never committed.

## 5. Rebuild and check

```bash
cd backend
uv sync --extra audio-build
# the shards 0, 5, 10 of the pack and fma_metadata.zip must be in their caches (see the docstring)
uv run python evals/audio_set_build.py          # about 3 minutes, network and disk only
uv run python evals/audio_set_freeze.py freeze  # writes data/audio_eval/FREEZE.json
uv run python evals/audio_set_freeze.py verify --audio
```

`verify` fails if the manifest, the case list, the bars, the code that made them or any audio
file changed since the freeze. A stage run on the held-out partition is only valid if it passes.
