# Stage A, AcoustID: is the upload a released recording?

Measured on 16 December 2026 with `backend/evals/audio_acoustid_eval.py`: the dev partition, then
the held-out partition **once** (`data/audio_eval/heldout_runs/acoustid.json`). The design is in
[audio_check_plan.md](../design/audio_check_plan.md), stage A; the licence class in
[audio_licences.md](../design/audio_licences.md). Numbers on the synthetic classes are
**synthetic** (code-made covers and cut-ups, see [audio_eval_set.md](../design/audio_eval_set.md)).

**Non-commercial.** The AcoustID web service is free "for non-commercial use only". The stage
runs only while `AUDIO_NONCOMMERCIAL=true` and `ACOUSTID_API_KEY` is set (class `noncommercial`,
`audio/stages.py`); the evaluation calls the service on purpose and does not read the flag.
Only a Chromaprint fingerprint of the first 120 s and the duration leave the machine, never the
audio.

## 1. What was built

- `audio/acoustid_lookup.py`: `AcoustidLookup(api_key).identify(path)` runs `fpcalc` (the
  Chromaprint binary, a separate process) through pyacoustid and asks the service. The answer is
  an `AcoustidResult` (`match` with MusicBrainz recordings, `no_match`, or `unavailable` with a
  reason: a failed lookup is never turned into a "no"). Recordings below the score cut (0.8) are
  dropped; the API key is removed from error texts. pyacoustid is pointed at **https** (its
  default is plain http, which would send the key in clear text). Its rate limit (3 requests per
  second) is pyacoustid's own.
- Setup: `cd backend && uv sync --extra audio-acoustid`, `brew install chromaprint` (Linux:
  `apt install libchromaprint-tools`), the application key from
  [acoustid.org/new-application](https://acoustid.org/new-application) in `.env`
  (`ACOUSTID_API_KEY`), and `AUDIO_NONCOMMERCIAL=true` to switch the stage on. Chromaprint's own
  licence is LGPL-2.1 as a whole (it contains FFmpeg parts), so it stays a separate binary.
- 17 tests (`tests/audio/test_audio_acoustid.py`, `test_audio_stages.py`) with a fake
  fingerprinter and a fake lookup: no binary, no network, no key.

## 2. Protocol

The tracks of the eval set are Creative Commons tracks of the FMA pack, and **most are not in
AcoustID** (the first dev lookup of three tracks found none). "Found" alone would measure the
database, not the stage, so:

- The clean reference track is looked up first. A case counts only where that clean track is
  **known** (a recording with a score of at least the cut). Cases of a track the database does
  not know are reported apart (`matched_where_original_unknown`).
- **Found:** the case shares a MusicBrainz recording id with the clean track. **Wrong
  recording:** it matches, but shares none (must be 0). In a mix the loud partner track is what
  AcoustID hears: a match with the partner's recording (also looked up clean) is counted as
  `partner`, not as a wrong recording.
- **Negatives** are tracks that are not in the collection. A hit there is a known recording,
  not an error, unless it is a recording of a *reference* (that would be a wrong identification).
- Whole-song cases only: exact copies, altered copies without the excerpt classes, mixes,
  synthetic remixes and covers, negatives. The splice, stage F and partly-AI cases are not tested
  here (their expected answer is not a reference's recording).
- The query audio is exactly what the other stages get (`audio_set_query.py`), written as 16-bit
  WAV for `fpcalc`. The 16 kHz mono 24 kbps MP3 of the pack is the "clean" track.
- Answers are cached in `_cache/acoustid/` (git-ignored). Intervals are 95 % bootstrap over
  artists.

## 3. Results

Cut 0.8 (the default, fixed on dev before the held-out run). Rates are of the cases whose
clean track is known.

| | Dev | Held-out |
|---|---|---|
| clean tracks known to AcoustID | 9 of 35 (**2 artists**) | 55 of 120 (**13 artists**) |
| exact copies: mono 16 kHz, MP3 128, MP3 64 | 9 of 9 each | 55 of 55 each (1.000) |
| low-pass 4 kHz | 9 of 9 | 55 of 55 |
| noise 20 dB / 10 dB | 9 of 9 / 9 of 9 | 52 of 55 (0.945) / 50 of 55 (0.909) |
| reverb | 8 of 9 | 37 of 55 (0.673) |
| EQ | 3 of 9 | 25 of 55 (0.455, [0.24, 0.69]) |
| pitch +-2 semitones, speed +-5 and +8 %, stretch +-10 % | 0 | 0 of 55 each |
| mixed under another track (-6 / -12 dB): the reference | 0 | 1 of 55 / 0 of 55 |
| mixed: the loud **partner** is named instead | 1 / 1 | 10 / 14 |
| **wrong recording** | **0** | **0** |
| synthetic remixes and covers matched | 0 of 30 and 0 of 12 | 0 of 75 and 0 of 36 |
| negatives that are a known recording | 30 of 177 | 87 of 327 (27 %) |
| negatives that are a recording of a reference | 0 | 0 |
| lookup failures | 0 | 0 |

What follows:

- **A released recording is found when AcoustID knows it, and not wrongly**, through MP3 128 and
  64 kbps, mono 16 kHz, a 4 kHz low-pass and 20 dB of noise. Where the stage names a recording it
  is the right one: 0 wrong recordings in 2,478 held-out cases, and none of 327 negatives is a
  reference's recording.
- It is **not robust** to what changes the spectrum or the timing: EQ halves the hit rate and
  reverb loses a third, a pitch, speed or stretch change loses everything, and a copy mixed under
  another track is not found (the loud track is). This is a property of Chromaprint (its
  fingerprint is built from chroma features over time), not of the setup; stage B (landmarks) is what
  holds for mixes and short excerpts.
- **Coverage is the limit**, not accuracy: 46 % of the held-out clean tracks (26 % on dev) are in
  AcoustID, and 27 % of the *negatives* are too. "Not found" therefore says nothing about
  originality (the card must say so, as the plan words it), and "found" says only that this
  recording was submitted: it gives metadata, not a licence. Recent AI-generated releases are
  not expected to be there (not measured: no such set).
- **Score cut:** the lowest score of a correct exact-copy hit is 0.85 (held-out, 165 hits). At
  a cut of 0.5 instead of 0.8 the held-out numbers do not change except two more EQ hits and
  one more known negative (88 against 87), so 0.8 loses nothing measured; at 0.9 reverb falls
  to 0.11 and EQ to 0.24. One altered copy (EQ, `fma-142433`) matched a recording at 0.93
  although its clean version did not: a database miss on the clean file, not an error as far as
  can be told.

## 4. Against the plan's bar, and the limits

- The bar frozen in `bars.json` (stage A: at least 90 % found on exact and re-encoded copies,
  0 wrong-recording hits on negatives) names a *local set of released tracks that is not in this
  repository*. It does not exist, so **the bar itself is not judged**. On the FMA tracks that
  AcoustID knows the numbers would satisfy it (exact and re-encoded copies 100 %, 0 wrong), but
  those are 13 artists, and the interval over so few artists is wide.
- The known tracks are few and clustered: 2 artists on dev, 13 on held-out. The mixes, EQ and
  reverb rates rest on 55 tracks.
- The set has no commercial releases, so the question the stage exists for (is this a
  released song?) is tested with tracks that are only partly released. A local set of the
  developer's own released tracks (never committed) would test it properly.
- The service's terms, uptime and rate limit are a third party's. The stage fails open to
  `unavailable`, never to a verdict, and can be dropped without touching the other stages.
- Time: the held-out run (2,478 cases and 120 clean tracks) took about 33 minutes, bounded by
  the rate limit (3 requests per second), the transforms and other jobs on the same machine; the
  time of `fpcalc` and of the lookup alone was not measured separately.
