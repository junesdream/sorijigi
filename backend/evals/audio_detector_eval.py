"""Evaluate stage F (SONICS detector, audio/detector.py) on the frozen audio eval set.

    cd backend && uv run --extra audio --extra audio-build --extra audio-detector \
        python evals/audio_detector_eval.py --variant alpha-120s            # dev, one variant
    ... python evals/audio_detector_eval.py --variant all                    # dev, the three 120 s
    ... python evals/audio_detector_eval.py --partition heldout              # once

The dev partition chooses the variant and the threshold; both are then written into
audio/constants.py (DETECTOR_VARIANT, DETECTOR_THRESHOLD) **before** the held-out partition is
run, once: the script refuses unless the freeze verifies and refuses a second run (the result
file `data/audio_eval/heldout_runs/detector.json`). No LLM, no network after the weights.

Questions (docs/design/audio_eval_set.md, section 6, point 3): the human tracks of the pack are
MP3, 16 kHz, mono, 24 kbps and the Suno files 48 kHz stereo, so a detector could tell them apart
by format. **The headline is `f_ai_codec: pack_like` (Suno re-encoded the same way) against the
human tracks as they are.** The original-quality Suno row is shown with that warning; the human
tracks have one more row, MP3 128, for robustness. The audio of every case is exactly what
audio_set_query.query_audio gives: 16 kHz mono, the Suno files resampled by the frozen code
(scipy resample_poly; detector.prepare uses soxr for other rates, see its docstring).

Rates are at the threshold (a score at or above it is "flagged"); the AUC is threshold free.
"""

import argparse
import csv
import io
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import audio_detector_metrics as metrics  # noqa: E402
import audio_set_io as aio  # noqa: E402
import audio_set_query as aq  # noqa: E402
from audio_set_schema import Case, Manifest  # noqa: E402
from audio_stats import OUT, heldout_result, refuse_heldout_unless_allowed  # noqa: E402

from music_rights_agent.audio import constants  # noqa: E402
from music_rights_agent.audio.detector import load_detector  # noqa: E402

KINDS = ("f_ai", "f_ai_codec", "f_human", "f_human_codec", "partly_ai_synth")
HEADLINE = "f_ai_codec:pack_like"
GATED_VERSIONS = ("Suno v5.5", "Suno v5")  # TPR >= 90 % in the headline row (audio_set_bars.py)
VARIANTS = tuple(constants.SONICS_VARIANTS)


def group_of(case: Case) -> str:
    return f"{case.kind}:{case.transform or 'orig'}"


def version_of(stratum: str) -> str:
    return stratum.split(" (")[0]


def score_cases(partition: str, variant: str, device: str, limit: int) -> tuple[list[dict], dict]:
    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle)
                 if r["partition"] == partition and r["kind"] in KINDS]
    if limit and partition == "dev":
        seen: dict[str, int] = defaultdict(int)
        kept = []
        for case in cases:
            seen[group_of(case)] += 1
            if seen[group_of(case)] <= limit:
                kept.append(case)
        cases = kept
    cache = OUT / f"_cache/detector_dev_{variant}.json"
    known = json.loads(cache.read_text()) if partition == "dev" and cache.exists() else {}
    detector = load_detector(variant, device)
    reader = aio.Reader(manifest, aq.wanted_ids(cases))
    items = manifest.by_id()
    rows, started = [], time.time()
    for n, case in enumerate(cases):
        if case.case_id in known:
            score = known[case.case_id]
        else:
            wave = aq.query_audio(case, reader, manifest.seed).wave
            score = detector.score(wave, aio.RATE)
            known[case.case_id] = score
        rows.append({"case": case.case_id, "kind": case.kind, "transform": case.transform,
                     "group": group_of(case), "stratum": case.stratum, "query": case.query,
                     "artist": items[case.query].artist_id, "score": round(score, 6)})
        if n % 50 == 0:
            print(f"  {n}/{len(cases)}  {time.time() - started:.0f} s on {detector.device}",
                  flush=True)
    if partition == "dev":
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(known), encoding="utf-8")
    return rows, {"revision": detector.revision, "device": detector.device,
                  "seconds": round(time.time() - started, 1)}


def summarize(rows: list[dict], threshold: float) -> dict:
    rng = np.random.default_rng(0)

    def by(group: str) -> list[dict]:
        return [r for r in rows if r["group"] == group]

    human, _headline = by("f_human:orig"), by(HEADLINE)
    report: dict = {"threshold": threshold, "groups": {}, "false_positives": {}, "detection": {}}
    for group in sorted({r["group"] for r in rows}):
        report["groups"][group] = metrics.rate(by(group), threshold, rng)
    ai_groups = ("f_ai:orig", "f_ai_codec:mp3_128", HEADLINE)
    report["auc"] = {}
    for group in ai_groups:
        ai = by(group)
        if ai and human:
            lo, hi = metrics.auc_interval(ai, human, rng)
            report["auc"][group] = {"auc": round(metrics.auc([r["score"] for r in ai],
                                    [r["score"] for r in human]), 4), "ci95": [round(lo, 4),
                                    round(hi, 4)], "ai": len(ai), "human": len(human)}
    for group in ("f_human:orig", "f_human_codec:mp3_128"):
        genres = sorted({r["stratum"] for r in by(group)})
        report["false_positives"][group] = {g: metrics.rate(
            [r for r in by(group) if r["stratum"] == g], threshold, rng) for g in genres}
    for group in ai_groups:
        versions = sorted({version_of(r["stratum"]) for r in by(group)})
        report["detection"][group] = {v: metrics.rate(
            [r for r in by(group) if version_of(r["stratum"]) == v], threshold, rng)
            for v in versions}
    partly = {}
    for r in rows:
        if r["kind"] == "partly_ai_synth":
            partly.setdefault(f"{r['stratum']}:{r['transform'] or 'orig'}", []).append(r)
    report["partly_ai_synthetic"] = {k: metrics.rate(v, threshold, rng)
                                     for k, v in sorted(partly.items())}
    fp = report["groups"].get("f_human:orig", {})
    gates = {v: report["detection"][HEADLINE].get(v, {}) for v in GATED_VERSIONS
             if HEADLINE in report["detection"]}
    report["bars"] = {
        "fpr_le_0.5pct_and_upper_lt_2pct": bool(fp) and fp["rate"] <= 0.005
        and fp["cp_upper_one_sided"] < 0.02,
        "tpr_ge_90pct_pack_like": {v: g.get("rate", 0) >= 0.9 for v, g in gates.items()},
    }
    return report


def resampler_check(variant: str, device: str, threshold: float) -> dict:
    """Dev only: the Suno originals scored from their own 48 kHz with soxr (detector.prepare, what
    the authors' demo does) instead of the frozen reader's resample_poly. The headline row does
    not depend on it (its MP3 encoder cuts the band the resamplers differ in), the original-
    quality row might."""
    import soundfile as sf

    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle)
                 if r["partition"] == "dev" and r["kind"] == "f_ai" and not r["transform"]]
    detector, items = load_detector(variant, device), manifest.by_id()
    scores = []
    for case in cases:
        data, rate = sf.read(io.BytesIO((OUT / items[case.query].audio.ref).read_bytes()),
                             dtype="float32", always_2d=True)
        scores.append(detector.score(data.mean(axis=1), rate))
    flagged = sum(s >= threshold for s in scores)
    return {"tracks": len(scores), "flagged": flagged, "threshold": threshold,
            "mean_score": round(float(np.mean(scores)), 4)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--partition", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--variant", default=getattr(constants, "DETECTOR_VARIANT", "alpha-120s"),
                        help="dev: a variant or 'all'; heldout: the one in constants.py")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--resampler-check", action="store_true",
                        help="dev: Suno originals from their own rate with soxr, then stop")
    parser.add_argument("--limit", type=int, default=0, help="dev only: N cases per group")
    args = parser.parse_args()
    refuse_heldout_unless_allowed(args.partition, "detector")
    if args.resampler_check:
        print(json.dumps(resampler_check(args.variant, args.device, 0.78)))
        return
    if args.partition == "heldout":
        variant = constants.DETECTOR_VARIANT
        threshold_fixed = constants.DETECTOR_THRESHOLD
        if args.variant not in (variant, "all"):
            sys.exit(f"held-out is run with the variant of constants.py ({variant})")
        variants = [variant]
    else:
        variants = list(VARIANTS) if args.variant == "all" else [args.variant]
        threshold_fixed = None
    results = {}
    for variant in variants:
        print(f"== {variant} ({args.partition})", flush=True)
        rows, info = score_cases(args.partition, variant, args.device, args.limit)
        human = [r["score"] for r in rows if r["group"] == "f_human:orig"]
        threshold = (threshold_fixed if threshold_fixed is not None
                     else metrics.pick_threshold(human))
        results[variant] = {"info": info, "partition": args.partition,
                            "report": summarize(rows, threshold),
                            "at_model_cut_0.5": summarize(rows, 0.5)["groups"], "rows": rows}
        rep = results[variant]["report"]
        print(json.dumps({k: rep[k] for k in ("threshold", "auc", "bars")}, indent=1))
        for group, value in rep["groups"].items():
            print(f"  {group:32s} {value}")
    target = (heldout_result("detector") if args.partition == "heldout"
              else OUT / "_cache/detector_dev.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(results if args.partition == "dev" else results[variants[0]],
                                 indent=1), encoding="utf-8")
    print("written:", target)


if __name__ == "__main__":
    main()
