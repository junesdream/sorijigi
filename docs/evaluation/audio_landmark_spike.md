# Stage B, landmark fingerprints: audfprint against dejavu, and the first dev numbers

Measured on 16 December 2026: the spike and the first numbers on the **dev partition**
(sections 1 to 5, density 20), then the **one held-out run** at density 40 (section 7). The
design is in [audio_check_plan.md](../design/audio_check_plan.md), stage B; the set is in
[audio_eval_set.md](../design/audio_eval_set.md). Numbers on the synthetic classes are
**synthetic**: re-played melodies, cut-ups, mixes made by code, not real covers or remixes.

## 1. Decision

**audfprint** (Dan Ellis), vendored, as `music_rights_agent/audio/landmark.py`. The spike ran at
its default density 20; the developer then chose **density 40** for the stage and for the held-out
run (below).
dejavu's fingerprint finds more in short and partial queries, but only with 5 times the compute
and a SQL database it cannot run without; audfprint's gap on those classes is mostly closed by
a higher density, which costs RAM and is left as a measured option (section 4).

## 2. The two libraries, as found

| | audfprint | dejavu |
|---|---|---|
| Repository, last commit | dpwe/audfprint, `cb03ba9`, 23 Sep 2019 | worldveil/dejavu, `e56a4a2`, 2 Jun 2020 (default branch; the plan's "April 2024" push was not found in `git log`) |
| License (read in the repo) | MIT, Dan Ellis, Columbia University and Google | MIT, Will Drevo |
| Packaging | none (`setup.py` and `pyproject.toml` absent, not on PyPI): **vendored**, see `audio/vendor/audfprint/README.md` | `setup.py`, but PyPI has only `PyDejavu 0.1.3` of April 2015 |
| Runs on Python 3.12, numpy 2.5, scipy 1.18 | yes, no change to the algorithm (3 import patches) | `requirements.txt` does not resolve (`mysql-connector-python==8.0.17`, numpy 1.17, PyAudio 0.2.11, psycopg2 2.8.3 pinned); `fingerprint()` runs after skipping the package `__init__` |
| Index | fixed array in RAM (`2^bits x depth` uint32), saved by pickle (not used here) | **MySQL or PostgreSQL** only |
| Fingerprint | peaks on an 11 kHz spectrogram, 3 pairs per peak, 20 bit hash, about 20 hashes per second | 44.1 kHz, 4096 window, 5 pairs per peak, SHA-1 of (f1, f2, dt), about 80 hashes per second |
| Output | best offset, count, the query's matching time range | (song, offset) votes in SQL, count of the best offset |

How dejavu was run: its own `fingerprint()` with its defaults on audio converted to 44.1 kHz and
16-bit scale, and its SQL vote replaced by the same count in numpy (per reference, matches per
time difference, the best wins). It is **dejavu's algorithm, not dejavu as shipped**: no database
was involved. audfprint's `Analyzer`, `HashTable` and `Matcher` ran as they are, without its
ffmpeg file reader.

## 3. Protocol

`scripts/spike_landmark.py`. The same 135 dev tracks (35 references, 100 distractors; 533
minutes) are indexed. The same 352 queries: all copies, mixes and splices of 10 dev references
(`audio_set_transforms.py`, which also fixes the random values), 12 synthetic covers, 30
synthetic remixes, 100 dev negatives. A hit is the expected reference at a score that at most
1 % of the negatives reach (audfprint: 9, dejavu: 18; the largest negative scored 14 and 18).
Ten references per class means one miss is 10 points: read the table as a direction.

## 4. Results (hits of 10 unless stated)

| Class | audfprint | dejavu |
|---|---|---|
| exact copies (MP3 128, MP3 64, mono 16 kHz) | 10, 10, 10 | 10, 10, 10 |
| EQ, low-pass 4 kHz, reverb, noise 20 dB | 10 each | 10 each |
| noise 10 dB | 9 | 10 |
| excerpt 30 s, 10 s | 10, 10 | 10, 10 |
| **excerpt 5 s** | **5** | **10** |
| reference under another track, -6 dB / -12 dB | 5 / 6 | 8 / 7 |
| **10 s of the reference inside another track** | **7** | **10** |
| synthetic remix, cut-up as is | 10 of 10 | 10 of 10 |
| synthetic remix, each cut stretched and shifted | 0 of 10 | 0 of 10 |
| synthetic remix, cut-up under another track | 4 of 10 | 8 of 10 |
| tempo +-5 %, +8 %; pitch +-2 semitones | 0 (one at -2) | 0 |
| time stretch +-10 % (pitch kept) | 0 | 5 of 10 |
| synthetic covers | 0 of 12 | 0 of 12 |
| wrong reference at the threshold (all classes) | 0 | 0 |
| offset within 1 s of the truth, among hits | all | all |

Cost on the same 135 tracks: index time 58 s against 305 s; median fingerprint of a track 0.33 s
against 1.78 s; median query 0.48 s against 2.25 s; 638,638 hashes against 2,544,094; index
106 MB (a fixed table, 400 MB at the planned `2^20 x 100`) against 51 MB (20 bytes per hash,
about 4 GB for the whole pack of 8,802 tracks, and more in SQL). Peak RAM of the process 1.6 GB
and 1.3 GB (the evaluation data included).

What follows from it:

- Copies, EQ, noise, low-pass, reverb, MP3 and excerpts of 10 s or more are solved by both.
- The difference is the hash density: 5 s excerpts, a short sample inside a track, a reference
  under another track. Raising audfprint's density to 40 (dev, 12 cases per class, thresholds
  from negatives of the same length, `evals/audio_landmark_eval.py --density 40`): excerpt 5 s
  0.92, splice 1.00, mix -6 dB 0.67; density 20 gave 0.66, 0.63 and 0.51 over all 35 cases
  (a `min_count` of 3 instead of 5, tried on the same 12: 0.75, 0.75, 0.58, and the threshold for
  10 s excerpts rises from 1 to 6). Density 40 doubles the hashes (1.32 million for 135 tracks,
  about 90 million for the whole pack, which nearly fills a `2^20 x 100` table and needs `2^21`,
  800 MB).
- Neither survives a tempo or pitch change. dejavu's coarse time grid tolerates about half of
  the +-10 % stretches; that is not a feature to rely on, because the offsets of a stretched
  match are not constant.
- Nothing in the set is a cover or a re-recording, so "covers are not copies" was only tested
  on re-played melodies: 0 of 12 are reported as copies (the bar is at most 1 %).

## 5. The stage on the whole dev partition

The production module (`LandmarkIndex`, density 20, `min_count` 5, 2^20 x 100 table), 954 dev
cases (35 references with all their copies, 177 negatives), `evals/audio_landmark_eval.py`:

| Class | Hit rate (95 % bootstrap over artists) | Note |
|---|---|---|
| exact copies (3 codecs), EQ, low-pass, reverb, noise 20 dB, excerpt 30 s and 10 s | 1.000 [1.0, 1.0] each, n = 35 | all offsets within 1 s |
| noise 10 dB | 0.943 [0.88, 1.0] | |
| excerpt 5 s | 0.657 [0.58, 0.73] | 23 of 23 hits have the right offset |
| reference under another track, -12 / -6 dB | 0.514 [0.30, 0.74] / 0.514 [0.31, 0.67] | one wrong reference at -6 dB |
| 10 s sample inside another track | 0.629 [0.40, 0.87] | 22 of 22 offsets right |
| synthetic remix: cut-up / stretched and shifted / under another track | 10 of 10 / 0 of 10 / 3 of 10 | |
| tempo, pitch, stretch changes | 0.000 | the known limit |
| synthetic covers reported as a copy | 0 of 12 | |

- Thresholds (lowest score that at most 1 % of the negatives reach): 13 for full-length
  queries; for excerpts of 30 s, 10 s and 5 s, negatives were cut to the same length because a
  score grows with the length (7, then every match above the matcher's own minimum of 5).
  **One of 177 negatives reaches it** (0.6 %, inside the 1 % gate, but one track is a thin
  basis: the dev partition has 177 negatives from 34 artists).
- The false alarms concentrate in electronic music: the three highest negatives (31, 12 and 9
  hashes) are two electronic tracks and one rock track against unrelated tracks of other
  artists. Steady synthetic tones and loops produce landmarks that repeat. Per-genre false-alarm
  rates are a held-out report row.
- The B bars of `audio_set_bars.py` on dev (indicative only: dev is for tuning): copies, EQ,
  noise 20 dB, excerpts of 10 s and 30 s at 1.000 (bar 95 %); offsets within 1 s in all hits
  (bar 90 %); synthetic cut-ups 10 of 10 (bar 90 %, the other variants are reported, not
  gated); covers 0 of 12 (bar at most 1 %).

## 6. What was not done, and the limits

- **The held-out run is done and cannot be repeated** (section 7). Its parameters (density 40,
  `min_count` 5) were fixed before it; nothing was tuned on it. The dev numbers of section 5 are
  at density 20 and are not the numbers of the stage as it now is.
- The spike used 10 references per class on one machine at low priority (times include other
  work). It compares algorithms at equal queries, not products. dejavu without its database is
  an interpretation of how its vote works (it is the count of its `align_matches`).
- Index size and query time at the whole pack (8,802 tracks): measured on the local shards
  (2,032 tracks) and extrapolated, see [audio_landmark_index.md](audio_landmark_index.md).
- The 8 dev artists with references and 177 negatives make every dev interval wide.
- "No match" is not a clearance and a match is a pointer to listen, not a finding.

## 7. The held-out run (density 40, once)

`evals/audio_landmark_eval.py --partition heldout --density 40`: the freeze verified, collection
of 361 tracks (120 references and 241 distractors, 3.08 million hashes), 2,958 cases, 327
negatives from 54 artists. The result is `data/audio_eval/heldout_runs/landmark.json` (every
case); a second run refuses. Hit rate with 95 % bootstrap interval over artists, n = 120 per
class unless stated:

| Class | Hit rate | Offset within 1 s |
|---|---|---|
| exact copies (3 codecs), EQ, low-pass 4 kHz, reverb, noise 10 and 20 dB | 1.000 [1.0, 1.0] each | 120 of 120 each |
| excerpt 30 s / 10 s | 1.000 / 1.000 | 119 of 120 / 117 of 120 |
| excerpt 5 s | 0.950 [0.90, 0.99] | 109 of 114 |
| 10 s sample inside another track (`splice10`) | 0.900 [0.82, 0.96] | 108 of 108 |
| reference under another track, -6 dB / -12 dB | 0.792 [0.71, 0.87] / 0.725 [0.63, 0.81] | all hits |
| pitch of 2 semitones, up / down | 0.058 / 0.050 | |
| speed +-5 to 8 %, stretch +-10 % | 0.000 to 0.008 | |
| synthetic cut-up (n = 25) / stretched and shifted / under another track | 25 of 25 / 0 of 25 / 13 of 25 | |
| synthetic covers reported as a copy (n = 36) | 0 of 36 | |

- **Thresholds** (lowest score at most 1 % of the negatives reach, negatives cut to the same
  length for excerpts): 23 for full-length queries, 10 for 30 s, 8 for 10 s, 1 for 5 s (the
  matcher's own minimum of 5 hashes is the limit there). At density 20 the dev threshold was 13;
  doubling the hashes also doubles what unrelated tracks collect.
- **False alarms:** 3 of 327 negatives reach 23 (0.9 %, inside the gate): a hip-hop track
  (score 38, 1 of 27 hip-hop negatives), a rock track (23, 1 of 86) and an international track
  (34, 1 of 10). The 8 negatives that are another album of a reference's artist: 0. Three more
  hits name a *wrong reference* above the threshold: two speed +8 % copies and one mix at
  -12 dB, so a wrong id is possible at about the rate of a false alarm.
- **Against the bars** (`audio_set_bars.py`, stage B): copies and excerpts, 95 % on every listed
  class: **met** (all 1.000; the per-genre false-alarm rates are not reported with an interval
  because a genre has 10 to 86 negatives, see the three above). Time offset within 1 s in at
  least 90 % of hits: **met** (334 of 342 over splice10, excerpt 10 s and 5 s, 97.7 %).
  Synthetic cut-up at least 90 %: **met** (25 of 25; the tempo-changed cut-up 0 of 25 and the
  one under another track 13 of 25 are reported, not gated). Synthetic covers at most 1 %
  reported as a copy: **met** (0 of 36).
- **Dev against held-out:** the held-out rates are higher where density mattered (excerpt 5 s
  0.95 against 0.66; a reference under another track 0.79 and 0.73 against 0.51; the 10 s
  sample 0.90 against 0.63), as the density-40 trial on dev suggested. The two runs differ in
  more than the density: the held-out collection has 361 tracks, the dev one 135, so the
  threshold of 23 (13 on dev) comes from both the density and the larger collection. Neither is
  the collection of the product (up to 8,802 tracks): more distractors mean more false alarms
  and a higher threshold, which is why the index measurements
  ([audio_landmark_index.md](audio_landmark_index.md)) matter.
- **Limits that remain:** a tempo or pitch change is not found (as in section 4); the synthetic
  classes are synthetic; the negatives come from 54 artists.
