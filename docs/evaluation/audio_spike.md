# Audio similarity spike (P7.1)

Question: can an uploaded track be embedded with a pretrained audio model (CLAP) and compared with
about 30 license-free reference songs, so that the result is a **risk hint** (score + most similar
songs) for a human? This spike measures cost and quality before any app code is written.

- Script: `backend/scripts/spike_clap.py` (not part of the app). Install: `uv sync --extra audio`.
- Run: `cd backend && uv run python scripts/spike_clap.py data/audio_spike`
- Raw numbers: `backend/data/audio_spike/results.json` (git-ignored, together with the clips).
- Machine: Apple M1, 8 cores, 8 GB RAM, macOS, torch 2.15.0 (macOS CPU wheel, 4 threads by default),
  transformers 5.24.1. **Linux numbers will differ**; see "Deployment impact".

## Method

- A 30 s clip is split into 10 s windows (CLAP's input length), each window is embedded and the
  embeddings are averaged and L2-normalized. 512 dimensions for both models.
- Clip = 30 s taken 20 s into the track. Three altered copies per clip: **cut to 15 s**, **+5 %
  tempo** (librosa time stretch), **light noise** (30 dB signal-to-noise).
- Cosine similarity of every altered copy to its original ("same track") vs. to every other clip
  and its copies ("other tracks"). **Gap = lowest same-track score minus highest other-track
  score**; we want it clearly positive. Also: is the nearest original of each altered copy the right
  one (top-1, 18 copies)?
- **Centered**: the mean embedding of the reference set is subtracted before the cosine (the real
  system has ~30 references to compute it from). With only 6 clips this is optimistic.
- Each model runs in its own subprocess for a clean peak-RAM number (`ru_maxrss`).

### Test clips (Wikimedia Commons, kept out of git)

| Clip | Title / artist | License | Source |
|---|---|---|---|
| electronic | 15-200-minutes.opus, Complex Numbers | CC BY-SA 4.0 | [commons](https://commons.wikimedia.org/wiki/File:15-200-minutes.opus) |
| jazz | Jazz at the park.ogg, Manwithmetalpig | CC0 | [commons](https://commons.wikimedia.org/wiki/File:Jazz_at_the_park.ogg) |
| rock | Norespect-Tarriers.ogg, No respect | CC BY-SA 3.0 | [commons](https://commons.wikimedia.org/wiki/File:Norespect-Tarriers.ogg) |
| classical (piano) | Schubert - Piano Sonatas - 2 Andante.ogg | CC BY-SA 2.0 | [commons](https://commons.wikimedia.org/wiki/File:Schubert_-_Piano_Sonatas_-_2_Andante.ogg) |
| folk | Infraction - Never Alone (Acoustic Indie Folk).opus | CC BY 3.0 | [commons](https://commons.wikimedia.org/wiki/File:Infraction_%E2%80%93_Never_Alone_(Acoustic_Indie_Folk).opus) |
| ambient | Loyalty Freak Music - 06 - The graveyard.ogg | CC0 | [commons](https://commons.wikimedia.org/wiki/File:Loyalty_Freak_Music_-_06_-_The_graveyard.ogg) |

Licenses are as stated on the Commons file pages when fetched. The clips are only used locally to
measure embeddings and are not redistributed. A first Mozart `.oga` clip was replaced: libsndfile
cannot read Ogg files with a Skeleton stream ("unimplemented format"), so uploads in that form
would need another decoder.

## Results

### Cost (CPU, this machine)

| | `laion/larger_clap_music` | `laion/clap-htsat-unfused` |
|---|---|---|
| Weights on disk (`pytorch_model.bin`) | 776 MB | 614 MB |
| Download (first run, home connection) | ~26 s | ~23 s |
| Imports (torch + transformers) | 3.8 s | 4.3 s |
| Model load | 1.95 s | 2.24 s |
| RSS after load / after first embedding | 320 / 486 MB | 303 / 396 MB |
| Peak RSS of the whole spike process | 892 MB | 813 MB |
| Embed a 30 s clip, first call | 1.34 s | 0.64 s |
| Embed a 30 s clip, warm (median of 3), 4 threads | 0.36 s | 0.31 s |
| Same, limited to 2 threads | 0.39 s | 0.31 s |
| Embedding size | 512 | 512 |

The peak includes audio decoding, time stretching and the other clips, so it is a ceiling for the
spike, not a measured figure for the app. Timings on a 2 vCPU Linux server were **not measured**;
expect a few times slower than the M1, still around a second per 30 s clip.

### Quality (6 clips, 18 altered copies)

Mean similarity of the altered copies to their own original (lowest value in brackets):

| | `larger_clap_music` raw | `clap-htsat-unfused` raw | `larger_clap_music` centered | `clap-htsat-unfused` centered |
|---|---|---|---|---|
| cut to 15 s | 0.997 (0.994) | 0.979 (0.960) | 0.906 (0.760) | 0.962 (0.928) |
| +5 % tempo | 0.977 (0.896) | 0.914 (0.850) | 0.721 (0.351) | 0.847 (0.698) |
| noise 30 dB | 1.000 (1.000) | 0.911 (0.798) | 0.999 (0.996) | 0.864 (0.727) |
| **Other tracks: mean / highest** | 0.905 / 0.995 | 0.332 / 0.704 | -0.068 / 0.902 | -0.191 / 0.286 |
| **Gap** (lowest same minus highest other) | **-0.098** | **+0.093** | **-0.551** | **+0.411** |
| Top-1 nearest original correct | 15/18 | **18/18** | 15/18 | **18/18** |
| White noise vs. the songs (mean cosine) | **0.905** | 0.060 | | |
| Same song, other 30 s part (mean / lowest) | 0.992 / 0.978 | 0.912 / 0.829 | | |

**`larger_clap_music` does not work with this pipeline.** All its embeddings point almost the same
way: unrelated songs score 0.90 on average, and a clip of pure white noise scores 0.95-0.998 against
most songs (0.06 for the other model). Its gap is negative even after centering. It gives
identical numbers with transformers 4.57.6 (checked), so this is not a transformers 5 regression;
I did not find the root cause (conversion of the checkpoint or a different expected preprocessing).
Its near-1.0 scores for noisy copies are an artifact of that, not robustness.

**`clap-htsat-unfused` separates cleanly.** Every altered copy finds its original (18/18). The raw gap
is small (+0.093: the lowest same-track score 0.798 vs. the highest other 0.704), the centered gap is
clear (+0.411: 0.698 vs. 0.286). The weakest alterations are +5 % tempo and noise (down to ~0.70-0.80
centered); a different part of the same song still scores 0.83-0.96, far above unrelated songs.

Caveats: only 6 clips from 6 genres, one machine, one noise level; the centering mean was fitted on
the same 6 clips; no threshold was calibrated. This shows that the model *can* separate the cases,
not what score means "risky". A threshold needs the real 30 references and some deliberate
look-alikes.

## Recommended model

**`laion/clap-htsat-unfused`** (Apache-2.0): clear separation, smaller (614 MB), faster, lower RAM.
Use centered cosine (subtract the reference-set mean) and report the score as a hint with the most
similar references, never as a verdict. Pin the revision: the weights are a pickle
(`pytorch_model.bin`, no safetensors), so only load the pinned LAION repo.

## Reference sources for ~30 songs

| Source | License per track | Commercial-safe | Download | Metadata |
|---|---|---|---|---|
| **FMA, commercial-only pack on Hugging Face** (`benjamin-paine/free-music-archive-commercial-16khz-full`) | yes: class label per track (CC-BY 1.0-4.0, CC0, Public Domain Mark, CC-Sampling+, Free Art License, FMA Sound Recording Common Law) | yes: pre-filtered, no NC and no ND class among the 10 | Parquet, 13 shards (first one 454 MB, all 10.5 GB), no login, `datasets` streaming or one file | title, artist, album, `url` (freemusicarchive.org), license, copyright |
| FMA original (`fma_small` etc.) | `tracks.csv` has a license column | no: contains NC licenses, filter needed | 7+ GB zips | rich (genres, tags) |
| MTG-Jamendo | CC, per track | mostly no: sampled tracks are CC BY-NC-SA | scripted download of many GB | artist, title, url |
| ccMixter | per upload | filterable | query API, per-file download | per upload (API parameters not verified here) |
| Wikimedia Commons (used for this spike) | yes, per file | yes if filtered | direct file URL, rate-limited (HTTP 429) | title, author, license, page URL |

**Recommendation: the FMA commercial-only pack.** It is the only one that gives per-track licenses,
a commercial-safe pre-filter, a simple download and the metadata we need (title, artist, url) in one
place. Pick the 30 songs with a script from one shard:

- keep only CC0, Public Domain Mark and CC-BY (1.0-4.0). Drop *FMA Sound Recording Common Law*,
  *Free Art License* (copyleft) and *CC-Sampling+* (unusual terms);
- drop rows with an empty `url` (several of the first rows have none);
- store title, artist, url, license and attribution in the Chroma metadata and show them next to the score.

Caveats: (1) the pack is a third-party repackaging of FMA (its card licenses the metadata under
CC BY 4.0, the audio keeps each artist's license): verify each chosen track on its FMA page before
shipping it. (2) **The audio is 16 kHz** while CLAP expects 48 kHz. Reference and uploaded tracks
should both go through the same 16 kHz round trip, and the effect on the scores must be tested in
P7.2 with the real references. (3) The license counts seen through the dataset-viewer statistics
(for example CC-BY 4.0: 2,120, CC-BY 3.0: 1,783, CC0: 752, Public Domain Mark: 196) cover only
5,417 of the 8,802 rows; I did not download a shard.

## Deployment impact

- **RAM:** about 0.4 GB resident with the model loaded and one embedding done, up to ~0.8-0.9 GB
  peak in the spike. Plan for **at least 2 GB** for the process if it shares a container with the
  API (the API alone is far smaller). Load the model lazily, once, and serialize embeddings (one at a time).
- **CPU torch wheel on Linux:** the default PyPI Linux wheel is 539 MB and pulls the CUDA libraries.
  The CPU wheel from the PyTorch index (`torch-2.15.0+cpu`, x86_64) is **210 MB**. `pyproject.toml`
  maps `torch` to that index on Linux only (`[tool.uv.sources]`, explicit index); macOS keeps the
  PyPI wheel (139 MB). The `audio` extra is optional: `uv sync` and CI do not install it.
- **Image size:** the audio extra adds about 1 GB installed (macOS venv: torch 595 MB, llvmlite
  130 MB, scipy 76 MB, transformers 63 MB, scikit-learn 32 MB, numpy 26 MB, numba 19 MB) plus
  **614 MB of model weights**: roughly **+1.6 GB** for the image. Estimated, no Docker build was run.
  **librosa** brings numba, llvmlite and scikit-learn (~190 MB of the above). The app only needs
  decoding and resampling, so P7.2 can use `soundfile` + `scipy.signal.resample_poly` and drop
  librosa (time stretching was only needed for this test).
- **Startup:** about 4 s of imports + 2 s model load + 0.6 s first embedding. Bake the weights
  into the image or a volume (the first download took ~25 s).
- **Decoding limits:** soundfile/libsndfile 1.2.2 read Ogg Vorbis and Opus here; MP3, FLAC and WAV
  are supported by libsndfile but **MP3 was not tested**; AAC/M4A need ffmpeg (not installed). Ogg
  files with a Skeleton stream fail. Uploads need a size and duration limit.
- **Reproduce:** `cd backend && uv sync --extra audio && uv run python scripts/spike_clap.py data/audio_spike`
  (put the clips in `data/audio_spike/`; a plain `uv sync` removes the audio packages again).

## Sources

- [FMA: A Dataset For Music Analysis](https://arxiv.org/abs/1612.01840) (paper), [github.com/mdeff/fma](https://github.com/mdeff/fma)
- [FMA commercial 16 kHz pack on Hugging Face](https://huggingface.co/datasets/benjamin-paine/free-music-archive-commercial-16khz-full)
- [MTG-Jamendo dataset](https://mtg.github.io/mtg-jamendo-dataset)
- [ccMixter query API](https://ccmixter.org/query-api)
- [laion/larger_clap_music](https://huggingface.co/laion/larger_clap_music), [laion/clap-htsat-unfused](https://huggingface.co/laion/clap-htsat-unfused)
