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

- 496 tracks are what the production index holds today. Reference growth (step 2: about 1,000
  tracks with the label audit, then the whole pack) is not done.
- Queries were cut from tracks of the same shards, one in 40 by a hash of the id (12 to 44 per
  row), without the transforms of the eval set: this is a speed and fill measurement, not an
  accuracy one (accuracy: [audio_landmark_spike.md](audio_landmark_spike.md), section 7).
- One machine, one process, a Python loop in audfprint's matcher; no concurrency was measured.
- RSS readings come from `ps` on macOS (see section 3).
