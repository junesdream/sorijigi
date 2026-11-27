"""Spike: compare two CLAP checkpoints for audio similarity (not part of the app).

Measures per model: download and load time, peak RAM, embedding time of a 30 s clip on CPU,
embedding size, and a quality smoke test: do altered copies of a clip (cut to 15 s, +5 % tempo,
light noise) stay clearly closer to their original than other songs do?

    uv sync --extra audio --extra audio-spike   # the spike also needs librosa
    uv run python scripts/spike_clap.py data/audio_spike          # both models
    uv run python scripts/spike_clap.py data/audio_spike --models laion/clap-htsat-unfused

The audio dir holds a handful of Creative Commons clips (any format libsndfile reads). Every
model runs in its own subprocess (`python -I`, so nothing is imported from the audio dir) to get
a clean peak-RAM number. Results are printed and written to <audio dir>/results.json.
"""

import argparse
import json
import platform
import resource
import statistics
import subprocess
import sys
import time
from itertools import combinations
from pathlib import Path

MODELS = ["laion/larger_clap_music", "laion/clap-htsat-unfused"]
SR = 48_000  # CLAP's sampling rate
WINDOW_S = 10  # CLAP takes 10 s per input: longer audio is split into windows and averaged
CLIP_S = 30
ALTERATIONS = ("cut15s", "tempo+5%", "noise30dB")


def peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS, KB on Linux
    return peak / 1024**2 if platform.system() == "Darwin" else peak / 1024


def windows(wave, min_tail_s: float = 5.0):
    size = WINDOW_S * SR
    parts = [wave[i : i + size] for i in range(0, len(wave), size)]
    return [p for p in parts if len(p) >= min_tail_s * SR] or parts[:1]


def cosine(a, b) -> float:
    return float(a @ b)  # embeddings are L2-normalized


def alterations(wave, rng):
    import librosa
    import numpy as np

    noise_rms = np.sqrt(np.mean(wave**2)) / 10 ** (30 / 20)  # 30 dB signal-to-noise
    return {
        "cut15s": wave[: 15 * SR],
        "tempo+5%": librosa.effects.time_stretch(wave, rate=1.05),
        "noise30dB": (wave + rng.normal(0, noise_rms, len(wave))).astype(wave.dtype),
    }


def score(names, orig, alt, rng, transform) -> dict:
    """Similarity of altered copies to their original vs. to other songs (after `transform`)."""
    o = {n: transform(v) for n, v in orig.items()}
    a = {k: transform(v) for k, v in alt.items()}
    same = {x: [cosine(o[n], a[(n, x)]) for n in names] for x in ALTERATIONS}
    other_orig = [cosine(o[x], o[y]) for x, y in combinations(names, 2)]
    other_alt = [
        cosine(o[n], a[(m, x)]) for n in names for m in names if n != m for x in ALTERATIONS
    ]
    nearest = [
        max(names, key=lambda c: cosine(o[c], a[(n, x)])) == n for n in names for x in ALTERATIONS
    ]
    all_same = [v for values in same.values() for v in values]
    return {
        "same_track_altered": {x: [round(v, 3) for v in vs] for x, vs in same.items()},
        "same_track_min": round(min(all_same), 3),
        "same_track_mean": round(statistics.mean(all_same), 3),
        "other_track_orig_mean": round(statistics.mean(other_orig), 3),
        "other_track_max": round(max(other_orig + other_alt), 3),
        "gap": round(min(all_same) - max(other_orig + other_alt), 3),
        "top1_correct": f"{sum(nearest)}/{len(nearest)}",
    }


def measure(model_id: str, audio_dir: Path) -> dict:
    t0 = time.perf_counter()
    import librosa
    import numpy as np
    import torch
    from huggingface_hub import snapshot_download
    from transformers import ClapModel, ClapProcessor

    import_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    snapshot_download(model_id)  # separate from the load time below
    download_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    model = ClapModel.from_pretrained(model_id).eval()
    extractor = ClapProcessor.from_pretrained(model_id).feature_extractor
    load_s = time.perf_counter() - t0
    rss_after_load = peak_rss_mb()

    def embed(wave):
        parts = windows(wave)
        inputs = extractor(parts, sampling_rate=SR, truncation="trunc", return_tensors="pt")
        with torch.inference_mode():
            out = model.get_audio_features(**inputs)
        vectors = out if isinstance(out, torch.Tensor) else out.pooler_output
        mean = vectors.mean(dim=0).numpy()
        return mean / np.linalg.norm(mean)

    files = sorted(
        p
        for p in audio_dir.iterdir()
        if p.suffix in {".ogg", ".oga", ".opus", ".mp3", ".wav", ".flac"}
    )
    rng = np.random.default_rng(0)
    clips, extra = {}, {}
    for path in files:
        duration = librosa.get_duration(path=path)
        start = 20.0 if duration > 20 + CLIP_S else 0.0
        clips[path.stem], _ = librosa.load(path, sr=SR, mono=True, offset=start, duration=CLIP_S)
        if duration > start + 35 + CLIP_S:  # another part of the same song
            extra[path.stem], _ = librosa.load(
                path, sr=SR, mono=True, offset=start + 35, duration=CLIP_S
            )

    first = next(iter(clips.values()))
    timings = {}
    t0 = time.perf_counter()
    embed(first)
    timings["embed_30s_cold_s"] = time.perf_counter() - t0
    rss_after_embed = peak_rss_mb()

    def warm(label):
        runs = []
        for _ in range(3):
            t0 = time.perf_counter()
            embed(first)
            runs.append(time.perf_counter() - t0)
        timings[label] = statistics.median(runs)

    threads = torch.get_num_threads()
    warm("embed_30s_warm_s")
    torch.set_num_threads(2)  # a small server
    warm("embed_30s_2threads_s")
    torch.set_num_threads(threads)

    orig = {name: embed(w) for name, w in clips.items()}
    alt = {(n, a): embed(w) for n, wave in clips.items() for a, w in alterations(wave, rng).items()}
    segment = {n: embed(w) for n, w in extra.items()}
    names = list(orig)
    # Sanity: white noise should look like none of the songs (a collapsed model says otherwise).
    noise_vec = embed(rng.normal(0, 0.1, CLIP_S * SR).astype("float32"))
    noise_cos = [cosine(noise_vec, orig[n]) for n in names]
    # Centered: subtract the mean embedding of the reference set (the real system has ~30 songs),
    # which removes a shared direction that can dominate raw cosine similarity.
    centre = np.mean([orig[n] for n in names], axis=0)

    def centred(v):
        c = v - centre
        return c / np.linalg.norm(c)

    quality = {"raw": score(names, orig, alt, rng, lambda v: v)}
    quality["centered"] = score(names, orig, alt, rng, centred)
    return {
        "model": model_id,
        "dim": int(len(next(iter(orig.values())))),
        "torch": torch.__version__,
        "threads": threads,
        "cpu": platform.processor() or platform.machine(),
        "import_s": round(import_s, 2),
        "download_s": round(download_s, 1),
        "load_s": round(load_s, 2),
        "rss_after_load_mb": round(rss_after_load),
        "rss_after_first_embed_mb": round(rss_after_embed),
        "rss_peak_mb": round(peak_rss_mb()),
        **{k: round(v, 2) for k, v in timings.items()},
        "clips": names,
        "white_noise_vs_songs_mean_cos": round(statistics.mean(noise_cos), 3),
        "quality": quality,
        "same_song_other_segment": {n: round(cosine(orig[n], segment[n]), 3) for n in segment},
    }


def run_all(models: list[str], audio_dir: Path) -> None:
    results = []
    for model_id in models:
        print(f"== {model_id}", flush=True)
        done = subprocess.run(
            [sys.executable, "-I", __file__, "--child", model_id, str(audio_dir)],
            capture_output=True,
            text=True,
        )
        if done.returncode != 0:
            sys.exit(done.stderr[-3000:])
        results.append(json.loads(done.stdout.strip().splitlines()[-1]))
        print(json.dumps(results[-1], indent=1), flush=True)
    (audio_dir / "results.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("audio_dir", type=Path)
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--child", metavar="MODEL", help="internal: measure one model, print JSON")
    args = parser.parse_args()
    if args.child:
        print(json.dumps(measure(args.child, args.audio_dir)))
    else:
        run_all(args.models, args.audio_dir)
