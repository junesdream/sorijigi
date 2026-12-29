"""Stage C (Demucs) and stage F (SONICS) on the CPU and on Apple MPS: time per track, and whether
the two devices agree. No LLM, no network (the weights must be cached).

    cd backend && uv run --no-sync python evals/audio_device_bench.py --device cpu
    cd backend && uv run --no-sync python evals/audio_device_bench.py --device mps
    cd backend && uv run --no-sync python evals/audio_device_bench.py --report

One process per device, so its peak memory is its own. A run takes the first N full-length Suno
tracks of `data/audio_eval/_cache/suno` (sorted by file name, so every run uses the same ones),
decodes them the way the worker does, then times what the worker does with them: Demucs on the
first DEMUCS_MAX_SECONDS (`stems.separate`) and the detector's one stretch (`Detector.assess`).
A warm-up call on 8 s of the first track comes first and is reported on its own (MPS compiles its
kernels on the first call). `--report` compares the two runs: the median time per track, the
score difference of the detector, and how close the MPS stems are to the CPU stems (SNR in dB, the
CPU stems as the signal). The runs are stored in `data/audio_eval/_cache/device_bench/`; the report
is printed and written to `data/audio_eval/device_bench.json`.
Results: docs/evaluation/audio_device.md.
"""

import argparse
import io
import json
import platform
import resource
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "src"))

import numpy as np  # noqa: E402

from music_rights_agent.audio import embed, stems  # noqa: E402
from music_rights_agent.audio.constants import DEMUCS_MAX_SECONDS, DETECTOR_VARIANT  # noqa: E402
from music_rights_agent.audio.detector import load_detector, pick_device  # noqa: E402

DATA = HERE.parent / "data" / "audio_eval"
TRACKS = DATA / "_cache" / "suno"
RUNS = DATA / "_cache" / "device_bench"
REPORT = DATA / "device_bench.json"


def peak_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6  # bytes on macOS


def timed(call):
    started = time.perf_counter()
    result = call()
    return result, round(time.perf_counter() - started, 3)


def run(device: str, count: int) -> None:
    if pick_device(device) != device:
        sys.exit(f"{device} is not usable here (the child-process probe failed or is unavailable)")
    import torch

    files = sorted(TRACKS.glob("*.mp3"))[:count]
    if len(files) < count:
        sys.exit(f"only {len(files)} tracks in {TRACKS}")
    RUNS.mkdir(parents=True, exist_ok=True)
    tracks = [embed.decode_mono(io.BytesIO(path.read_bytes())) for path in files]
    warm = (tracks[0][0][: 8 * tracks[0][1]], tracks[0][1])

    detector, detector_load = timed(lambda: load_detector(DETECTOR_VARIANT, device))
    assert detector.device == device
    _, stems_load = timed(stems.load_model)
    _, detector_first = timed(lambda: detector.assess(*warm))
    _, stems_first = timed(lambda: stems.separate(*warm, device=device))

    rows = []
    for index, (path, (wave, rate)) in enumerate(zip(files, tracks, strict=True)):
        scored, detector_s = timed(lambda w=wave, r=rate: detector.assess(w, r))
        parts, stems_s = timed(
            lambda w=wave, r=rate: stems.separate(w[: DEMUCS_MAX_SECONDS * r], r, device=device)
        )
        assert detector.device == device, "the detector left the device during the run"
        np.save(RUNS / f"{device}_{index}_vocals.npy", parts.vocals)
        np.save(RUNS / f"{device}_{index}_instrumental.npy", parts.instrumental)
        rows.append({
            "track": path.stem, "seconds": round(len(wave) / rate, 1), "rate": rate,
            "detector_s": detector_s, "score": scored.score,
            "stems_s": stems_s, "split_seconds": round(len(parts.vocals) / parts.rate, 1),
        })
        print(f"{device} {path.stem[:8]} {rows[-1]['seconds']:6.1f} s  detector {detector_s:6.3f} s"
              f"  stems {stems_s:7.2f} s", flush=True)

    out = {
        "device": device, "torch": torch.__version__, "macos": platform.mac_ver()[0],
        "machine": platform.machine(), "detector_variant": DETECTOR_VARIANT,
        "detector_load_s": detector_load, "stems_load_s": stems_load,
        "detector_first_call_s": detector_first, "stems_first_call_s": stems_first,
        "peak_process_mb": round(peak_mb()), "tracks": rows,
    }
    (RUNS / f"{device}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"peak process size {out['peak_process_mb']} MB; {RUNS / f'{device}.json'}")


def snr_db(reference: np.ndarray, other: np.ndarray) -> float:
    noise = float(np.sum((reference - other) ** 2)) + 1e-12
    return round(10 * np.log10(float(np.sum(reference**2)) / noise), 1)


def report() -> None:
    cpu, mps = (json.loads((RUNS / f"{d}.json").read_text()) for d in ("cpu", "mps"))
    assert [t["track"] for t in cpu["tracks"]] == [t["track"] for t in mps["tracks"]]
    both = list(zip(cpu["tracks"], mps["tracks"], strict=True))
    summary: dict = {"cpu": {k: v for k, v in cpu.items() if k != "tracks"},
                     "mps": {k: v for k, v in mps.items() if k != "tracks"}, "tracks": []}
    for index, (c, m) in enumerate(both):
        stem_snr = {
            name: snr_db(np.load(RUNS / f"cpu_{index}_{name}.npy"),
                         np.load(RUNS / f"mps_{index}_{name}.npy"))
            for name in ("vocals", "instrumental")
        }
        summary["tracks"].append({
            "track": c["track"], "seconds": c["seconds"],
            "detector_cpu_s": c["detector_s"], "detector_mps_s": m["detector_s"],
            "score_cpu": c["score"], "score_mps": m["score"],
            "score_difference": round(abs(c["score"] - m["score"]), 5),
            "stems_cpu_s": c["stems_s"], "stems_mps_s": m["stems_s"], "stem_snr_db": stem_snr,
        })
    rows = summary["tracks"]
    for key in ("detector_cpu_s", "detector_mps_s", "stems_cpu_s", "stems_mps_s"):
        summary[f"median_{key}"] = round(statistics.median(r[key] for r in rows), 3)
    summary["stems_speedup"] = round(
        summary["median_stems_cpu_s"] / summary["median_stems_mps_s"], 2)
    summary["detector_speedup"] = round(
        summary["median_detector_cpu_s"] / summary["median_detector_mps_s"], 2)
    summary["max_score_difference"] = max(r["score_difference"] for r in rows)
    summary["min_stem_snr_db"] = min(min(r["stem_snr_db"].values()) for r in rows)
    REPORT.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "tracks"}, indent=2))
    for r in rows:
        print(r["track"][:8], r["seconds"], "s | detector", r["detector_cpu_s"], "->",
              r["detector_mps_s"], "| score", r["score_cpu"], "->", r["score_mps"], "| stems",
              r["stems_cpu_s"], "->", r["stems_mps_s"], "| SNR", r["stem_snr_db"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--device", choices=["cpu", "mps"])
    parser.add_argument("--tracks", type=int, default=5)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.report:
        report()
    elif args.device:
        run(args.device, args.tracks)
    else:
        parser.error("give --device cpu|mps, or --report")
