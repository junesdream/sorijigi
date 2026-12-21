"""AI-detector v2: a linear probe on CLAP embeddings, against SONICS, at full bandwidth.

    cd backend && uv run --no-sync python evals/audio_probe_eval.py features   # embed, cached
    cd backend && uv run --no-sync python evals/audio_probe_eval.py dev        # fit, choose
    cd backend && uv run --no-sync python evals/audio_probe_eval.py heldout    # once

Data: evals/audio_probe_data.py (full-quality FMA clips, CC BY/CC0/PD; more Suno CC BY tracks).
Every input is a 30 s clip (FMA's clips are 30 s; a Suno track is cut at a seeded place) in two
formats: `orig` (as the file is) and `matched` (both sides mono, 44.1 kHz, MP3 128 kbps, so the
format cannot tell them apart; the headline). Features: the CLAP embedding of the app
(audio/embed.py; 3 windows of 10 s) and, for comparison, the SONICS score of stage F (its
120 s input is zero-padded: SONICS sees less than it was made for, said in the report).

Dev (`dev`): train = human clips of dev-partition artists + the extra Suno tracks + the frozen
set's dev Suno tracks. A logistic regression on the standardized embedding; C by grouped 5-fold
cross-validation (human clips grouped by artist). The threshold: the lowest score at which at
most 0.5 % of the out-of-fold human scores are flagged (as stage F). **Held out by generator**:
trained without v5 and tested on v5, and the same for v5.5 (Suno only: one vendor, one creator).
Held-out (`heldout`, once): the frozen held-out Suno tracks (97) and the held-out artists' clips.
The bars are stage F's (evals/audio_set_bars.py), on the `matched` row. No LLM; CPU.
"""

import argparse
import hashlib
import io
import json
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

from audio_probe_data import FMA_ZIP, PROBE  # noqa: E402
from audio_set_transforms import mp3_roundtrip, resample  # noqa: E402
from audio_stats import OUT, heldout_result  # noqa: E402
from probe_stats import fit_and_choose, report_rows  # noqa: E402

CLIP_S = 30
MATCHED_RATE, MATCHED_KBPS = 44_100, 128
FORMATS = ("orig", "matched")
FEATURES = PROBE / "features.npz"
DEV_RESULT = PROBE / "probe_dev.json"


def decode(data: bytes) -> tuple[np.ndarray, int]:
    wave, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    return wave.mean(axis=1), rate


def clip_of(wave: np.ndarray, rate: int, key: str) -> np.ndarray:
    """30 s at a place fixed by the id (the middle 80 % of the track)."""
    n = CLIP_S * rate
    if len(wave) <= n:
        return wave
    frac = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 1000 / 1000
    lo, hi = int(0.1 * len(wave)), max(int(0.1 * len(wave)), int(0.9 * len(wave)) - n)
    start = lo + int(frac * (hi - lo))
    return wave[start: start + n]


def formatted(wave: np.ndarray, rate: int, fmt: str) -> tuple[np.ndarray, int]:
    if fmt == "orig":
        return wave, rate
    return mp3_roundtrip(resample(wave, rate, MATCHED_RATE), MATCHED_RATE, MATCHED_KBPS), \
        MATCHED_RATE


def inputs() -> list[dict]:
    """Every clip: id, side (human/ai), group, version, use (train/test) and how to read it."""
    rows = []
    fma = json.loads((PROBE / "fma_clips.json").read_text(encoding="utf-8"))["clips"]
    for c in fma:
        rows.append({"id": c["id"], "ai": 0, "group": c["artist_id"], "version": "human",
                     "genre": c["genre"], "use": "train" if c["partition"] == "dev" else "test",
                     "zip": c["member"]})
    extra = json.loads((PROBE / "suno_train.json").read_text(encoding="utf-8"))["tracks"]
    for t in extra:
        rows.append({"id": t["id"], "ai": 1, "group": t["id"], "version": t["version"],
                     "genre": "", "use": "train", "file": str(OUT / t["file"])})
    frozen = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))["items"]
    for i in frozen:
        if i["source"] == "suno_cc":
            version = i["ai_tool"].split()[1]
            rows.append({"id": i["id"], "ai": 1, "group": i["id"], "version": version,
                         "genre": "", "use": "train" if i["partition"] == "dev" else "test",
                         "file": str(OUT / i["audio"]["ref"])})
    return rows


def features(_: argparse.Namespace) -> None:
    from music_rights_agent.audio.constants import DETECTOR_VARIANT
    from music_rights_agent.audio.detector import load_detector
    from music_rights_agent.audio.embed import embed_waveform

    rows = inputs()
    done = dict(np.load(FEATURES, allow_pickle=False)) if FEATURES.exists() else {}
    detector = load_detector(DETECTOR_VARIANT, "cpu")
    t0 = time.time()
    with zipfile.ZipFile(FMA_ZIP) as z:
        for n, row in enumerate(rows):
            if f"{row['id']}|matched|clap" in done:
                continue
            try:
                data = z.read(row["zip"]) if "zip" in row else Path(row["file"]).read_bytes()
                wave, rate = decode(data)
            except Exception as error:  # noqa: BLE001 - a broken file is skipped and counted
                print(f"  unreadable {row['id']}: {error}", flush=True)
                continue
            wave = clip_of(wave, rate, row["id"])
            for fmt in FORMATS:
                w, r = formatted(wave, rate, fmt)
                done[f"{row['id']}|{fmt}|clap"] = embed_waveform(w, r)
                done[f"{row['id']}|{fmt}|sonics"] = np.array([detector.score(w, r)])
            if n % 100 == 0:
                print(f"  {n}/{len(rows)}  {time.time() - t0:.0f} s", flush=True)
                np.savez(FEATURES, **done)
    np.savez(FEATURES, **done)
    print(f"{len(done) // 4} clips with features -> {FEATURES}")


def table(rows: list[dict], fmt: str) -> tuple[list[dict], np.ndarray, np.ndarray]:
    store = np.load(FEATURES, allow_pickle=False)
    kept = [r for r in rows if f"{r['id']}|{fmt}|clap" in store]
    x = np.stack([store[f"{r['id']}|{fmt}|clap"] for r in kept]).astype(np.float64)
    sonics = np.array([float(store[f"{r['id']}|{fmt}|sonics"][0]) for r in kept])
    return kept, x, sonics


def dev(_: argparse.Namespace) -> None:
    result = {}
    for fmt in FORMATS:
        kept, x, sonics = table([r for r in inputs() if r["use"] == "train"], fmt)
        result[fmt] = fit_and_choose(kept, x, sonics)
        print(fmt, json.dumps({k: v for k, v in result[fmt].items() if k != "weights"}, indent=1))
    DEV_RESULT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("written:", DEV_RESULT)


def heldout(_: argparse.Namespace) -> None:
    target = heldout_result("probe")
    if target.exists():
        sys.exit("refused: the held-out run of the probe was already made")
    chosen = json.loads(DEV_RESULT.read_text(encoding="utf-8"))
    out = {}
    for fmt in FORMATS:
        kept, x, sonics = table([r for r in inputs() if r["use"] == "test"], fmt)
        out[fmt] = report_rows(kept, x, sonics, chosen[fmt])
        print(fmt, json.dumps({k: v for k, v in out[fmt].items() if k != "scores"}, indent=1))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("written:", target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["features", "dev", "heldout"])
    args = parser.parse_args()
    {"features": features, "dev": dev, "heldout": heldout}[args.command](args)


if __name__ == "__main__":
    main()
