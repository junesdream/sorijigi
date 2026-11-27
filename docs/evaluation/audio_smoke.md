# Audio upload smoke test (P7.3c)

End-to-end check of `POST /runs/{run_id}/audio` with the real model (`laion/clap-htsat-unfused`,
pinned revision) and the real reference collection (28 verified references). A separate uvicorn
process (`AUDIO_ENABLED=true`, own data dir, port 8010) was called with httpx, one new run per
upload. Apple M1, 8 cores, 8 GB, torch 2.15 CPU, one worker. RAM is the resident set of the server
process (`ps`, sampled every 50 ms). The inputs were made from the FMA shard and a CC clip and are
not in the repo.

## Results

| Upload | HTTP | Time | Top 3 (centered cosine, 2 decimals) |
|---|---|---|---|
| Text file renamed `.mp3` | 415 `unsupported_format` | 0.6 s | none |
| **Held-out track** (Bach prelude, WAV, 16 kHz mono, 108 s): first request, includes model load | 200 | 4.2 s | Waldstein sonata 0.86, Computer Music/Post-Fordism 0.44, Limoges (Mussorgsky) 0.43 |
| Same held-out track again (model loaded) | 200 | 0.9 s | identical |
| **Altered copy of a reference** ("Getting Older": +5 % speed, i.e. tempo and pitch, plus a band-pass EQ; WAV) | 200 | 1.0 s | **Getting Older 0.93**, Lotti Missa 0.42, Track 07 0.24 |
| The reference itself, original FMA MP3 (16 kHz mono, 976 KB) | 200 | 1.1 s | **Getting Older 1.00**, Lotti Missa 0.51, Preface 0.28 |
| Real-format MP3: a CC folk clip, 44.1 kHz stereo 128 kbps, 60 s, not in the collection | 200 | 0.6 s | Sans Souci 0.56, I Dream So Vividly 0.39, Holy Mother Fuck 0.39 |

The held-out track and the CC clip are not in the collection, so a high score for them means
"sounds similar", not "same recording".

### Server RAM

| Moment | RSS |
|---|---|
| Server started, audio on, model not loaded | 147 MB |
| After the rejected text file (no model load) | 204 MB |
| First valid upload (model load + embedding), peak | 931 MB (863 MB in a first run) |
| Later uploads, peak | 741-1,087 MB |
| Later uploads, after the request | 590-930 MB (the process does not give memory back reliably) |
| Highest value seen | 1,087 MB |

The run was repeated once (the first attempt hit the 5/hour limit of `POST /runs` on the sixth
run, so it was restarted with a higher limit); both runs agree: 4-5 s cold, about 1 s warm, peaks
of 0.86-1.09 GB.

## Findings

- **A clearly altered copy of a reference is found**: 0.93 against 0.42 for the next reference,
  even after +5 % speed and an EQ change, and the exact reference scores 1.00. The model also
  survives the MP3 round trip of a 16 kHz file.
- **A different track by someone else can score almost as high**: the held-out Bach prelude (a
  piano piece that is not in the collection) scores 0.86 against a Beethoven piano sonata. That is
  close to the altered copy's 0.93. The score measures style, not identity, so the output stays a
  hint with its references and licenses, with no threshold and no verdict.
- **No score bands yet.** One altered copy, one held-out track and one unrelated clip are not
  enough to place a boundary. P7.5 decides the bands, using the 15 held-out tracks and altered
  copies of all references; the overlap of "hard negatives" (0.69-0.87) and altered copies is the
  thing to measure there.
- **Cost:** about 1 s per upload when warm (4-5 s for the first one), and plan for about 1.1 GB of
  RAM for the server process with the model loaded (peaks of 0.9-1.1 GB, sampled at 50 ms, so a
  shorter spike could be missed). With one analysis at a time this is the whole audio cost.
- **Limits of this test:** one machine, one pass per input, 28 references, 6 uploads; the Linux CPU
  timing and RAM are not measured; the "real MP3" was made by encoding a CC clip (LAME via
  libsndfile), plus the FMA original MP3 above; no very long or silent uploads were tried.
