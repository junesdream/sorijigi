"""Stage F headline again with soxr, the resampler of production (audio/detector.prepare).

    cd backend && uv run --extra audio --extra audio-build --extra audio-detector \
        python evals/audio_detector_soxr.py                       # dev
    ... python evals/audio_detector_soxr.py --partition heldout   # once

The first evaluation (audio_detector_eval.py) fed the detector the frozen reader's audio: Suno
files resampled from 48 kHz to 16 kHz by scipy `resample_poly`. The same song scored 0.12 with soxr
and 0.47 with `resample_poly`, so this redoes the Suno rows the way production does it: the file
at its own rate, mono, soxr to 16 kHz, **then the frozen transform** (`pack_like`: mono, 16 kHz,
MP3 24 kbps; `mp3_128`) with the same seeded generator as `audio_set_query.query_audio`. The human
tracks are 16 kHz files of the pack that nothing resamples, so their scores are the first run's
(same audio, same model). Variant, threshold and the cases are those of the first run: nothing is
tuned. Partly-AI items are stored 16 kHz files and are not redone.

**The held-out partition is looked at a second time here**, on the developer's explicit request
(17 December 2026); the result goes to `heldout_runs/detector_soxr.json`, separate from the first.
"""

import argparse
import csv
import io
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import audio_detector_eval as base  # noqa: E402
import audio_set_query as aq  # noqa: E402
from audio_set_schema import Case, Manifest  # noqa: E402
from audio_set_transforms import RATE, apply  # noqa: E402
from audio_stats import OUT, heldout_result, refuse_heldout_unless_allowed  # noqa: E402

from music_rights_agent.audio import constants  # noqa: E402
from music_rights_agent.audio.detector import load_detector  # noqa: E402

AI_KINDS = ("f_ai", "f_ai_codec")
HUMAN_KINDS = ("f_human", "f_human_codec")


def soxr_wave(path: Path) -> np.ndarray:
    import soundfile as sf
    import soxr

    data, rate = sf.read(io.BytesIO(path.read_bytes()), dtype="float32", always_2d=True)
    return soxr.resample(data.mean(axis=1), rate, RATE, quality="HQ").astype(np.float32)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--partition", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--variant", default=constants.DETECTOR_VARIANT)
    args = parser.parse_args()
    refuse_heldout_unless_allowed(args.partition, "detector_soxr")
    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    items = manifest.by_id()
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle)
                 if r["partition"] == args.partition and r["kind"] in AI_KINDS]
    if args.partition == "heldout":
        first = json.loads(heldout_result("detector").read_text(encoding="utf-8"))
        human_rows, threshold = first["rows"], constants.DETECTOR_THRESHOLD
    else:
        scores = json.loads((OUT / f"_cache/detector_dev_{args.variant}.json").read_text())
        human_rows = None
        threshold = None
    detector, started, rows = load_detector(args.variant, "auto"), time.time(), []
    for n, case in enumerate(cases):
        wave = soxr_wave(OUT / items[case.query].audio.ref)
        if case.transform:
            wave = apply(case.transform, wave, RATE, aq.case_rng(case, manifest.seed), None).wave
        score = detector.score(wave, RATE)
        rows.append({"case": case.case_id, "kind": case.kind, "transform": case.transform,
                     "group": base.group_of(case), "stratum": case.stratum, "query": case.query,
                     "artist": items[case.query].artist_id, "score": round(score, 6)})
        if n % 25 == 0:
            print(f"  {n}/{len(cases)}  {time.time() - started:.0f} s", flush=True)
    if human_rows is None:  # dev: the human rows are in the first run's score cache
        with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
            humans = [Case(**r) for r in csv.DictReader(handle)
                      if r["partition"] == "dev" and r["kind"] in HUMAN_KINDS]
        human_rows = [{"case": c.case_id, "kind": c.kind, "transform": c.transform,
                       "group": base.group_of(c), "stratum": c.stratum, "query": c.query,
                       "artist": items[c.query].artist_id, "score": scores[c.case_id]}
                      for c in humans]
        on_dev = [r["score"] for r in human_rows if r["group"] == "f_human:orig"]
        threshold = base.metrics.pick_threshold(on_dev)
    human_rows = [r for r in human_rows if r["kind"] in HUMAN_KINDS]
    everything = human_rows + rows
    report = base.summarize(everything, threshold)
    print(json.dumps({k: report[k] for k in ("threshold", "auc", "bars")}, indent=1))
    for group, value in report["groups"].items():
        print(f"  {group:30s} {value}"[:200])
    for group, by_version in report["detection"].items():
        found = ", ".join(f"{v} {x['flagged']}/{x['n']}" for v, x in by_version.items())
        print(f"  {group}: {found}")
    target = (heldout_result("detector_soxr") if args.partition == "heldout"
              else OUT / "_cache/detector_soxr_dev.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"partition": args.partition, "variant": args.variant,
                                  "report": report, "rows": rows}, indent=1), encoding="utf-8")
    print("written:", target)


if __name__ == "__main__":
    main()
