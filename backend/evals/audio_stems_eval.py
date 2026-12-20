"""Stage C ablation: does searching the Demucs stems find a reference under another track?

    cd backend && uv run --extra audio --extra audio-build --extra audio-stems \
        python evals/audio_stems_eval.py [--per-class 16] [--negatives 30] [--window 60]

A **dev-partition subset** (separating audio costs about as long as the audio on this CPU, and the
queries are whole tracks of 3.5 minutes at the median): the **first WINDOW seconds** of the first N
`mixed` cases per level (the reference at -6 and -12 dB under another track, from the first second
to the end of the shorter track, so the window holds it) and of the first M negatives.
Every query is searched three ways in the production landmark index of the partition's
collection (production density): the full mix, the instrumental stem and the vocals stem. The
threshold is the lowest score that at most 1 % of the dev negatives
reach **as full mixes of the same window** (all of them, no separation needed), the same rule as
audio_landmark_eval.py and applied unchanged to the stems (they have fewer peaks, so it is strict
for them). False alarms of the stems are counted on the M separated negatives. Scores are cached
per case in `data/audio_eval/_cache/stems_dev_{window}s.json`: an interrupted run resumes.
The held-out partition is not touched. Report: docs/evaluation/audio_stems.md.
"""

import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import audio_set_io as aio  # noqa: E402
import audio_set_query as aq  # noqa: E402
from audio_set_schema import Case, Manifest  # noqa: E402
from audio_set_transforms import RATE  # noqa: E402
from audio_stats import OUT  # noqa: E402

from music_rights_agent.audio import stems  # noqa: E402
from music_rights_agent.audio.landmark import LandmarkIndex  # noqa: E402

FALSE_ALARM = 0.01
WAYS = ("full", "instrumental", "vocals")


def threshold(scores: list[int]) -> int:
    """Lowest score reached by at most FALSE_ALARM of the negatives."""
    ranked = sorted(scores, reverse=True)
    allowed = int(FALSE_ALARM * len(ranked))
    return ranked[allowed] + 1 if len(ranked) > allowed else 1


def top(index: LandmarkIndex, wave, rate: int) -> dict:
    found = (index.query(wave, rate, top=1) or [None])[0]
    return {"score": found.score if found else 0, "found": found.reference_id if found else ""}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--per-class", type=int, default=16, help="mixed cases per level")
    parser.add_argument("--negatives", type=int, default=30, help="negatives that are separated")
    parser.add_argument("--window", type=int, default=60, help="seconds of each query used")
    args = parser.parse_args()
    cache = OUT / f"_cache/stems_dev_{args.window}s.json"
    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        every = [Case(**r) for r in csv.DictReader(handle) if r["partition"] == "dev"]
    seen: dict[str, int] = defaultdict(int)
    positives = []
    for case in every:
        if case.kind == "mixed" and seen[case.transform] < args.per_class:
            seen[case.transform] += 1
            positives.append(case)
    negatives = [c for c in every if c.kind in ("negative", "negative_same_artist")]
    collection = [i for i in manifest.items if i.partition == "dev" and i.in_collection
                  and i.source == "fma"]
    reader = aio.Reader(manifest, {i.id for i in collection} | aq.wanted_ids(positives + negatives))
    items = manifest.by_id()
    index = LandmarkIndex()
    for item in collection:
        index.add(item.id, reader.wave(item.id), RATE)
    print(f"indexed {len(collection)} tracks, density {index.density:g}", flush=True)

    done = json.loads(cache.read_text()) if cache.exists() else {}
    # 1. every negative as a full mix: the threshold (no separation)
    full_negatives = []
    for case in negatives:
        applied = aq.query_audio(case, reader, manifest.seed)
        full_negatives.append(top(index, applied.wave[: args.window * RATE], applied.rate)["score"])
    limit = threshold(full_negatives)
    print(f"threshold {limit} from {len(negatives)} negatives as full mixes", flush=True)

    # 2. the separated cases
    todo = positives + negatives[: args.negatives]
    started = time.time()
    for n, case in enumerate(todo):
        if case.case_id in done:
            continue
        applied = aq.query_audio(case, reader, manifest.seed)
        wave = applied.wave[: args.window * RATE]
        parts = stems.separate(wave, applied.rate)
        done[case.case_id] = {
            "kind": case.kind, "transform": case.transform, "expected": case.expected,
            "artist": items[case.query].artist_id, "seconds": round(len(wave) / RATE, 1),
            "full": top(index, wave, applied.rate),
            "instrumental": top(index, parts.instrumental, parts.rate),
            "vocals": top(index, parts.vocals, parts.rate)}
        cache.write_text(json.dumps(done), encoding="utf-8")
        print(f"  {n + 1}/{len(todo)}  {time.time() - started:.0f} s", flush=True)

    rows = [done[c.case_id] for c in todo]
    hit = lambda r, way: r[way]["score"] >= limit and r[way]["found"] == r["expected"]  # noqa: E731
    alarm = lambda r, way: r[way]["score"] >= limit  # noqa: E731
    report = {"window_s": args.window, "threshold": limit,
              "negatives_as_full_mix": len(negatives), "classes": {}}
    for level in sorted({r["transform"] for r in rows if r["kind"] == "mixed"}):
        mine = [r for r in rows if r["kind"] == "mixed" and r["transform"] == level]
        counts = {way: sum(hit(r, way) for r in mine) for way in WAYS}
        counts["any_stem"] = sum(hit(r, "instrumental") or hit(r, "vocals") for r in mine)
        counts["full_or_stem"] = sum(
            hit(r, "full") or hit(r, "instrumental") or hit(r, "vocals") for r in mine)
        counts["gained_by_stems"] = sum(
            not hit(r, "full") and (hit(r, "instrumental") or hit(r, "vocals")) for r in mine)
        report["classes"][level] = {"n": len(mine), **counts}
    separated = [r for r in rows if r["kind"] != "mixed"]
    report["negatives_separated"] = {
        "n": len(separated),
        **{way: sum(alarm(r, way) for r in separated) for way in WAYS},
        "any_stem": sum(alarm(r, "instrumental") or alarm(r, "vocals") for r in separated),
        "max_score": {way: max((r[way]["score"] for r in separated), default=0) for way in WAYS}}
    print(json.dumps(report, indent=1))
    (OUT / f"_cache/stems_dev_{args.window}s_report.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
