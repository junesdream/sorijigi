# Stage B, the production landmark index: build, RAM and query time

Measured on 16 December 2026 on one M1 Mac with 8 GB of RAM, one process, with
`backend/scripts/landmark_index.py` (`build`, `measure`). Stage design and the accuracy numbers:
[audio_landmark_spike.md](audio_landmark_spike.md). Density 40, `min_count` 5, hash table
`2^20` buckets x 100 slots (the defaults of `audio/constants.py`).

## 1. What was built

- **`data/audio_landmark/`: the index of the collection** (the 496 tracks of the eval set that
  are references or distractors, 28.6 hours of audio; their licence labels were checked against
  FMA, see [audio_eval_set.md](../design/audio_eval_set.md)). `index.json` plus three `.npy`
  arrays, no pickle; git-ignored (it is derived from the audio and 404 MB). Rebuild:
  `cd backend && uv run --extra audio --extra audio-build python scripts/landmark_index.py build`.
- **`data/audio_landmark_scale/`: a scale test, not a product.** Every track of the three FMA
  shards on this disk (2,032 tracks; 1,972 indexed, 115 hours). The labels of those tracks are
  not audited, so this index is only for measuring (`build --all-shards --out ...`).
- The collection is **not** the whole pack (8,802 tracks, 13 shards, 10.5 GB): three shards are
  on disk, and the label audit of step 2 of the plan has not been done for the rest. Numbers for
  8,802 are an extrapolation (section 4) and are marked so.
- **A track longer than 761 s cannot be indexed** (the time field has 15 bits of 23 ms; longer
  audio would alias): 60 of the 2,032 tracks (3 %) were skipped and are listed in `build.json`.
  None is in the 496-track collection. The product needs a rule for them (cut them into pieces
  with an offset, or index their first 12 minutes); it is not built.

## 2. The 496-track index

| | |
|---|---|
| build | 205 s, 0.41 s per track (no other job was running); the process peaks at 1.7 GB: the table is 400 MB, the rest is the shard audio being decoded and the libraries |
| save / load | 3.1 s / 0.1 s; 404 MB on disk |
| hashes | 4.40 million (43 per second of audio, about 8,900 per track) |
| table fill | 4.2 % of the slots; 1.2 % of the hashes were dropped; 0.03 % of the buckets are full |
| RAM of the loaded index | +408 MB (`ps` resident, 123 to 531 MB): the table is 400 MB by construction |
| query, 10 s excerpt | median 0.027 s, p95 0.048 s (hashing the query plus the vote) |
| query, 30 s excerpt | median 0.073 s, p95 0.094 s |
| query, whole track (about 200 s) | median 0.47 s, p95 1.14 s |
| tracks of the index found by those queries | 12 of 12 for each length (top hit, no threshold) |
| strongest hit of the 75 non-indexed queries (all three lengths) | 12 hashes (the full-length threshold of the held-out run was 23) |

Medians are of 12 queries per length (the 32 non-indexed 10 s excerpts: median 0.027 s); the
p95 of the whole-track row rests on 12 values. The time grows with the length of the query; how
it splits between the spectrogram, the peak picking and the vote was not measured.

## 3. The same queries on the 1,972-track index

The same 12 tracks per length, so the difference is the index and not the queries:

| | 496 tracks | 1,972 tracks |
|---|---|---|
| hashes | 4.40 million | 17.48 million |
| table fill / hashes dropped / full buckets | 4.2 % / 1.2 % / 0.03 % | 16.1 % / 3.7 % / 0.76 % |
| build per track | 0.41 s | 0.47 s (other jobs were running) |
| query 10 s, median (p95) | 0.027 s (0.048) | 0.033 s (0.065) |
| query 30 s | 0.073 s (0.094) | 0.086 s (0.144) |
| query whole track | 0.47 s (1.14) | 0.59 s (2.30) |
| found | 12 of 12 each | 12 of 12 each |

- A quadrupled collection costs about 25 % more query time on a whole track, and the tail grows
  (p95 2.3 s). Timing noise between two runs of 12 queries is of that order, so read it as
  "grows slowly with the fill", not as a rate.
- In a separate run over all 42 selected tracks of the 1,972-track index (a different query
  set, no threshold), the top hit was the right track in 40 of 42 10 s excerpts, 40 of 41 30 s
  excerpts and 12 of 12 whole tracks. At 496 tracks 12 of 12 were found, so a drop of recall
  with size is possible and **has not been measured with the held-out protocol**.
- RAM by `ps` reads +222 MB there (345 MB resident against 531 MB), lower than the 400 MB of the
  table, probably because macOS compressed pages while other jobs ran. Take the table size
  (400 MB) as the figure; the readings are a lower bound.

## 4. What the whole pack (8,802 tracks) would need: an extrapolation

Not built: the disk holds three of 13 shards. The model takes the measured bucket counts of the
1,972-track index and scales every bucket's expected count to the number of tracks (8,802 less
the 3 % that are too long: 8,540 tracks, about 76 million hashes). Applied to the 1,972-track
index itself it gives the measured 3.7 % dropped, 16 % fill and 0.8 % full buckets; that checks
the arithmetic, not the extrapolation.

| table | RAM | hashes dropped | buckets full | whole-track query (linear in the fill, two points) |
|---|---|---|---|---|
| `2^20 x 100` (now) | 400 MB | about 25 % | about 24 % | about 1.0 s |
| `2^21 x 100` | 800 MB | about 9 % | about 4 % | about 0.75 s |

- At the whole pack the present table is **too small**: a quarter of the hashes would be
  dropped (at random, once a bucket is full; the evidence is thinned, a match needs fewer than
  all of them, so recall falls gradually). A table of `2^21` buckets costs 800 MB and the hash
  space changes (`hashbits` 21), so **the thresholds and the bands must be measured again on the
  bigger index**: this is part of step 2.
- Build time: about 0.45 s per track, so about an hour for 8,540 tracks on this machine.
- The 8 GB Mac holds the 400 MB index easily; 800 MB is also fine. On a worker it is a load of
  a 0.4 to 0.8 GB file at start (0.1 s from a warm disk) and no model weights.
- The query time estimate is a line through two measurements with a noise of the size of the
  difference: take it as "around a second for a whole track, well under 0.2 s for an excerpt of
  30 s or less", not as a measurement.
- An index with dropped hashes is not reproducible bit for bit (the replacement is
  `random.randint`); one that never fills a bucket is.

## 5. Limits

- Sections 1 to 4 describe the 496-track index. Since 20 December 2026 the production index is the
  whole audited pack (section 6); the 496-track index is kept as `data/audio_landmark_496`.
- Queries were cut from tracks of the same shards, one in 40 by a hash of the id (12 to 44 per
  row), without the transforms of the eval set: this is a speed and fill measurement, not an
  accuracy one (accuracy: [audio_landmark_spike.md](audio_landmark_spike.md), section 7).
- One machine, one process, a Python loop in audfprint's matcher; no concurrency was measured.
- RSS readings come from `ps` on macOS (see section 3).

## 6. The whole pack, built (20 December 2026)

Apple M4 (32 GB), CPU. Scripts: `scripts/pack_collection.py` (audit), `scripts/pack_dedupe.py`
(twins), `scripts/landmark_index.py build --collection ... --hashbits 21`, and
`evals/audio_landmark_eval.py --index` (accuracy on the frozen set).

**What is in it.** All 13 shards of the pinned pack (8,802 tracks) went through the eval set's
licence audit: 6,356 pass (746 have no title, artist or link, 1,155 are outside 60-600 s, 458 have a
licence that is not allowed, 87 are spoken word; every remaining label agrees with FMA's own
metadata). The eval set's 504 queries and negatives are kept out, and so are **26 twins**: tracks
that are the same recording as an eval-set track under another FMA id (an album uploaded twice, a
"feat." spelt two ways, an instrumental of a vocal track). They were found by querying every eval
track whole against a first build (>= 200 aligned hashes; unrelated tracks reached at most 23, the
twins 218 to 14,442; the list with both titles is `data/audio_pack/duplicates.json`). Without that
step 7 dev negatives scored up to 10,333 and the limits meant nothing. **5,825 tracks, 670
artists, 346 hours** (one track is longer than the 761 s the time field holds and was skipped).

| | 496 tracks (`2^20`) | **5,825 tracks (`2^21`)** |
|---|---|---|
| hashes | 4.40 million | 51.5 million |
| dropped into full buckets | 1.2 % | **13.5 %** (the extrapolation of section 4 said about 9 % for 8,540) |
| build | 205 s | 2,063 s (0.35 s per track) |
| on disk / added RAM | 404 MB / +408 MB | 808 MB / +816 MB, loaded in 0.3 s |
| query 10 s / 30 s / whole track, median | 0.027 / 0.073 / 0.47 s | 0.025 / 0.063 / 0.27 s |

**Accuracy, held-out partition, once** (`heldout_runs/landmark_audio_landmark_pack.json`; the
index holds both partitions, so two held-out negatives that are twins of dev references were left
out by a rule written before the run: 325 negatives):

| Class | 361-track index | **5,825-track index** |
|---|---|---|
| exact copies (MP3 128/64, 16 kHz mono), EQ, low-pass, reverb, noise 20 dB, 30 s excerpt | 100 % | **100 %** |
| 10 s excerpt / 5 s excerpt | 100 % / 95 % | 99.2 % / 92.5 % |
| noise 10 dB | 100 % | 99.2 % |
| mixed under another track at -6 dB / -12 dB | 79 % / 73 % | **73 % / 61 %** |
| 10 s spliced into another track | 90 % | **66 %** |
| synthetic remix (cut-ups) | 51 % | 48 % |
| pitch, speed, time-stretch; synthetic covers | 0-6 % | 0 % |
| limit (1 % of the negatives), full length / 30 s / 10 s | 23 / 10 / 8 | **30 / 11 / 1** |
| offsets right, among the hits | 96-100 % | 96-100 % |

- **Bar B "copies and excerpts" is still met** (>= 95 % on every listed class); the offsets bar too.
- **Mixes and splices lose 6 to 24 points.** A mixed or spliced reference leaves fewer aligned
  hashes; with 13.5 % of all hashes dropped and 16 times more references, fewer of those cases
  clear a limit that is itself higher. Some "wrong reference" hits are the other song of the mix
  (its twin is a dev reference).
- **The four strongest negatives share audio with a pack track**: the instrumental of the same song
  (151, 136) and remixes of it (53, 28). Stage B finding them is right; they push the full-length
  limit from about 17 to 30, so the limit is conservative.
- **Limits in production** (`LANDMARK_LIMITS`): 30 at full length, 11 under 60 s, and under 20 s the
  matcher's own floor of 5 aligned hashes (the measured limit was 1: no negative cut to 10 s or 5 s
  matched at all at the 1 % rate). High is twice the limit, as before.
- **Duplicates inside the pack** (two pack tracks, neither in the eval set) were not removed: a hit
  can name one of two ids of the same recording. The `measure` run found the indexed track itself
  first for 122 of 131 pieces of 10 s and of 30 s and 12 of 12 whole tracks; whether the 9 misses
  are such twins was not checked.

