# Audio check: CPU or Apple MPS for stages C and F

Measured on 17 December 2026. Question: on the Mac mini that is now the development machine, does
Apple's GPU backend (MPS) run Demucs (stage C) and the SONICS detector (stage F), how much faster
is it than the CPU, and does it give the same answers? **Yes, 3 to 5 times faster, and the answers
are the same to the sixth decimal.** The earlier finding that MPS aborts the process was a
property of macOS 14.7 with PyTorch 2.15, not of the models.

## 1. Setup

| | |
|---|---|
| Machine | Mac mini, Apple M4 (10 cores), 32 GB, macOS 15.3.1 |
| Software | Python 3.12.10; PyTorch **2.14.1** (the version in `uv.lock`) and **2.15.0** (installed before the lock was re-solved) |
| Probe | `detector.mps_usable()` (a matrix product in a child process) passed on both versions, as did the half-precision probe of the reranker (`llm.mps_usable()`) on 2.15.0 |
| Tracks | the first 5 full-length Suno tracks of `data/audio_eval/_cache/suno` by file name: 215 s, 227 s, 245 s, 290 s and 479 s (MP3, decoded as the worker does) |
| Stage C | `stems.separate` on the first 120 s (`DEMUCS_MAX_SECONDS`), htdemucs, no shifts, overlap 0.25: only the device changes |
| Stage F | `Detector.assess`: one 120 s stretch (variant `alpha-120s`), the weights of the pinned revision |
| Protocol | one process per device (so peak memory is its own); a warm-up call on 8 s of audio comes first and is reported separately; then each track once, timed with `perf_counter` |
| Script | `backend/evals/audio_device_bench.py` (no LLM, no network once the weights are cached); the numbers are in `backend/data/audio_eval/device_bench.json` (the 2.14.1 run) |

## 2. Results (PyTorch 2.14.1, the locked version)

Median over the 5 tracks (the five times of a device are within 1 % of each other for C; F takes
a few hundredths of a second and is slowest on the longest track, 479 s):

| | CPU | MPS | Speed-up |
|---|---|---|---|
| **C: Demucs, 120 s of audio** | 54.2 s | **10.5 s** | 5.2x |
| **F: detector, one track** | 0.254 s | **0.080 s** | 3.2x |
| Model load (once per process) | C 0.27 s, F 0.22 s | C 0.23 s, F 0.27 s | |
| First call (kernels are built) | C 5.2 s, F 0.28 s | C 4.4 s, F 1.5 s | |
| Peak process size | 2.9 GB | 2.1 GB | |

On PyTorch 2.15.0 the CPU times are the same (C 54.7 s, F 0.273 s) and MPS is a little slower for
Demucs: **C 13.4 s (4.1x)**, F 0.086 s (3.2x), peak size 2.0 GB. The lock pins 2.14.1 because main's
`rerank` extra requires `torch < 2.15` (see `pyproject.toml`), so 2.14.1 is what a fresh
`scripts/setup_audio.sh` installs.

The whole of stage C also searches both stems (landmarks and CLAP style), which stays on the CPU.
Through the real stage function (`stage_stems.stems_stage`, one 245 s upload, 2.14.1) it took
**65.5 s with `AUDIO_DEVICE=cpu` and 15.2 s with `auto`**. Stage F took 0.74 s and 0.69 s there:
the stage also decodes the upload and loads the model on its first use, so it does not show the
speed-up of the model call itself. The detector's score on that upload was the same (0.0497) and
`load_detector` reported `cpu` and `mps` for the two settings.

## 3. Do both devices give the same answer?

| Check | Result |
|---|---|
| Detector score, CPU against MPS, 5 tracks | largest difference below 0.000001 (for example 0.844723 and 0.844724); the flag (threshold 0.78) is the same on every track, on 2.15.0 too (no track was near the threshold: the scores are 0.05, 0.17, 0.51, 0.84 and 0.98) |
| Demucs stems, MPS against CPU, 5 tracks, signal-to-noise ratio of the difference | vocals 93.8 to 126.4 dB, instrumental 123.7 to 128.4 dB (2.14.1); 94.7 dB and more on 2.15.0 |

An SNR above 90 dB is float32 rounding, far below what any search could see: the landmark and style
searches on the stems are unchanged by the device. So the measured results do **not** have to be
repeated: the error rates of the detector (`audio_detector.md`) and the gain of the stems
(`audio_stems.md`) were measured on the CPU and hold on MPS. The only way a flag could change is a
score within about 0.000001 of the threshold.

## 4. What changed in the code

- `audio/stems.py`: `separate(..., device="cpu")`. `apply_model` moves the model to the device and
  back, so the one loaded model serves every device. A `RuntimeError` or `NotImplementedError` on
  a device that is not the CPU (an operation the device lacks, or its memory) repeats the split on
  the CPU, like the detector already did.
- `audio/stage_stems.py` passes `pick_device(settings.audio_device)`: stage C now follows
  `AUDIO_DEVICE` (`auto | cpu | mps | cuda`), as stage F already did. `auto` is CUDA, else MPS if
  the child-process probe passes, else the CPU. The probe stays in `detector.py` (its tests
  patch it there).
- The default is unchanged (`auto`), so on this machine both stages now run on MPS; on a machine
  where the probe fails (macOS 14.7 with PyTorch 2.15 aborts on any `nn.Linear` on MPS) they run
  on the CPU as before. Set `AUDIO_DEVICE=cpu` to force the old behaviour.
- Stage C is **offered only where the split runs on a GPU** (`AUDIO_STEMS=auto`, the default):
  `stems_wanted` in `audio/stages.py` asks `pick_device` once, when the worker is made. On the CPU
  it took 65.5 s for one upload (against 15.2 s on MPS), so a CPU-only machine no longer runs it
  unless `AUDIO_STEMS=on`; `off` never runs it. An explicit `AUDIO_DEVICE=cpu` therefore also
  switches C off in `auto`.

## 5. Limits

- **One machine, five tracks, one run per device.** Times are stable within a run (1 %), but another
  Mac, another macOS or another PyTorch can differ: the 2.15.0 and 2.14.1 runs differ by 28 % for
  Demucs on MPS. The probe, not this table, decides whether MPS is used.
- **Whole-track timings are not a throughput claim.** The first call per process costs 1 to 5 s
  more (kernels), and the worker keeps its models only while the process lives.
- **Hosted use.** The numbers are for a Mac. A Linux container has no MPS; `auto` then uses CUDA if
  there is one (not tried here), else the CPU, where stage C still takes about 0.45 s per second of audio on this
  CPU and was 1 s per second on the M1 (`audio_stems.md`).
- **Earlier timings stay as they were.** `audio_stems.md` (M1 CPU) and `audio_detector.md` (CPU)
  are measurements of those evaluations and are not rewritten; this page is the comparison.

## 6. Reproduce

```bash
cd backend
uv run --no-sync python evals/audio_device_bench.py --device cpu     # 5 tracks, about 5 min
uv run --no-sync python evals/audio_device_bench.py --device mps     # about 1.5 min
uv run --no-sync python evals/audio_device_bench.py --report         # writes device_bench.json
```

It needs the cached Suno tracks (`data/audio_eval/_cache/suno`), the cached SONICS and Demucs
weights, and `scripts/setup_audio.sh` (Demucs is installed outside the lock). `--tracks N` changes
the number of tracks; the stems of both devices are kept in `data/audio_eval/_cache/device_bench/`
(git-ignored, about 170 MB) for the comparison.
