"""Evaluate stage B (landmark fingerprints, audio/landmark.py) on the frozen audio eval set.

    cd backend && uv run python evals/audio_landmark_eval.py                  # dev partition
    cd backend && uv run python evals/audio_landmark_eval.py --partition heldout   # once

The dev partition is for development (density, thresholds); the held-out partition may be run
**once**: the script refuses unless the freeze verifies and refuses a second run (the result file
`data/audio_eval/heldout_runs/landmark.json` is committed with the numbers). No model, no LLM.

    cd backend && uv run python evals/audio_landmark_eval.py --index data/audio_landmark_pack \
        [--partition heldout]      # a saved index (the whole pack); its held-out run is its own

The index holds the partition's collection (references and distractors), or, with --index, every
track of a saved index (the eval set's queries and negatives, and their twins, are not in it:
scripts/pack_collection.py). Every case of the kinds below is sent through it. A case is a hit
when the top match is the expected reference and its score reaches the threshold; the threshold
is the lowest score that at most 1 % of the negatives reach. A score grows with the length of the
query, so a class of short queries (excerpts) gets its threshold from negatives **cut to the same
length**. Intervals are bootstrapped over artists.
"""

import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import audio_set_io as aio  # noqa: E402
import audio_set_query as aq  # noqa: E402
from audio_set_schema import Case, Manifest  # noqa: E402
from audio_set_transforms import RATE  # noqa: E402
from audio_stats import OUT, heldout_result, interval, refuse_heldout_unless_allowed  # noqa: E402

from music_rights_agent.audio.landmark import LandmarkIndex  # noqa: E402

POSITIVE = ("exact_copy", "altered_copy", "mixed", "splice", "remix_synth", "cover_synth")
NEGATIVE = ("negative", "negative_same_artist")
CUT_S = {"excerpt30": 30, "excerpt10": 10, "excerpt5": 5}  # transforms with a short query
FALSE_ALARM = 0.01
OFFSET_TOLERANCE_S = 1.0


def threshold(scores: list[int]) -> int:
    """Lowest score reached by at most FALSE_ALARM of the negatives."""
    ranked = sorted(scores, reverse=True)
    allowed = int(FALSE_ALARM * len(ranked))
    return ranked[allowed] + 1 if len(ranked) > allowed else 1


def twins_in(names: set[str]) -> set[str]:
    """Eval tracks with a twin among `names` (scripts/pack_dedupe.py): the same recording under
    another FMA id. Inside the frozen set they only meet in an index of both partitions."""
    path = HERE.parent / "data/audio_pack/duplicates.json"
    if not path.exists():
        return set()
    return {t["eval_id"] for t in json.loads(path.read_text(encoding="utf-8"))["twins"]
            if t["pack_id"] in names}


def offset_ok(found_s: float, spans) -> bool | None:
    steady = [s for s in spans if s.time_scale == 1.0]
    if not steady:
        return None
    return any(abs(found_s - (s.parent_start_s - s.query_start_s)) <= OFFSET_TOLERANCE_S
               for s in steady)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--partition", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--density", type=float, default=None)
    parser.add_argument("--min-count", type=int, default=None, help="matches below it are dropped")
    parser.add_argument("--limit", type=int, default=0,
                        help="dev only: the first N positive cases per class (all negatives)")
    parser.add_argument("--tag", default="", help="dev only: suffix of the result file")
    parser.add_argument("--index", type=Path, default=None,
                        help="query this saved index instead of building the partition's")
    args = parser.parse_args()
    stage = f"landmark_{args.index.name}" if args.index else "landmark"
    refuse_heldout_unless_allowed(args.partition, stage)

    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle)
                 if r["partition"] == args.partition and r["kind"] in (*POSITIVE, *NEGATIVE)]
    if args.limit and args.partition == "dev":
        seen: dict[tuple[str, str], int] = defaultdict(int)
        kept = []
        for c in cases:
            seen[(c.kind, c.transform)] += 1
            if c.kind in NEGATIVE or seen[(c.kind, c.transform)] <= args.limit:
                kept.append(c)
        cases = kept
    collection = [i for i in manifest.items if i.partition == args.partition and i.in_collection
                  and i.source == "fma"]
    items = manifest.by_id()
    t0, left_out = time.time(), []
    if args.index:
        index = LandmarkIndex.load(args.index)
        if args.min_count:
            index.matcher.threshcount = args.min_count
        held = set(index.names)
        twins = twins_in(held)  # eval tracks that are the same recording as an indexed track
        left_out = sorted(c.query for c in cases if c.kind in NEGATIVE and c.query in twins)
        cases = [c for c in cases if not (c.kind in NEGATIVE and c.query in twins)]
        print(f"left out {len(left_out)} negatives with a twin in the index", flush=True)
        leaked = sorted({c.query for c in cases if c.kind in NEGATIVE} & held)
        if leaked or not {i.id for i in collection} <= held:
            sys.exit(f"the index holds negatives ({leaked[:3]}) or misses references")
        reader = aio.Reader(manifest, aq.wanted_ids(cases))
        print(f"loaded {len(held)} tracks in {time.time() - t0:.0f} s", flush=True)
    else:
        reader = aio.Reader(manifest, {i.id for i in collection} | aq.wanted_ids(cases))
        options = {"density": args.density, "min_count": args.min_count}
        index = LandmarkIndex(**{k: v for k, v in options.items() if v})
        for item in collection:
            index.add(item.id, reader.wave(item.id), RATE)
        print(f"indexed {len(collection)} tracks in {time.time() - t0:.0f} s", flush=True)
    size = len(index.names)

    rows, negatives = [], defaultdict(list)  # negatives[length bucket] = scores
    t0 = time.time()
    for n, case in enumerate(cases):
        applied = aq.query_audio(case, reader, manifest.seed)
        top = (index.query(applied.wave, applied.rate, top=1) or [None])[0]
        score = top.score if top else 0
        if case.kind in NEGATIVE:
            negatives[0].append(score)
            rng = aq.case_rng(case, manifest.seed)
            for seconds in set(CUT_S.values()):  # the same negative, cut to the short lengths
                if len(applied.wave) / RATE > seconds + 1:
                    start = int(rng.uniform(0, len(applied.wave) - seconds * RATE))
                    cut = applied.wave[start: start + seconds * RATE]
                    short = index.query(cut, applied.rate, top=1)
                    negatives[seconds].append(short[0].score if short else 0)
        rows.append({
            "case": case.case_id, "kind": case.kind, "transform": case.transform,
            "expected": case.expected, "found": top.reference_id if top else "", "score": score,
            "artist": items[case.query].artist_id, "stratum": case.stratum,
            "offset_ok": offset_ok(top.offset_s, aq.truth(case, applied, manifest))
            if top else None})
        if n % 100 == 0:
            print(f"  {n}/{len(cases)}  {time.time() - t0:.0f} s", flush=True)

    limits = {k: threshold(v) for k, v in negatives.items()}
    rng = np.random.default_rng(0)
    report: dict[str, dict] = {}
    for kind in POSITIVE:
        for transform in sorted({r["transform"] for r in rows if r["kind"] == kind}):
            mine = [r for r in rows if r["kind"] == kind and r["transform"] == transform]
            t = limits.get(CUT_S.get(transform, 0), limits[0])
            hits = [r["score"] >= t and r["found"] == r["expected"] for r in mine]
            offs = [r["offset_ok"] for r, h in zip(mine, hits, strict=True)
                    if h and r["offset_ok"] is not None]
            lo, hi = interval([(r["artist"], h) for r, h in zip(mine, hits, strict=True)], rng)
            report[f"{kind}:{transform or '-'}"] = {
                "n": len(mine), "tpr": round(sum(hits) / len(mine), 3),
                "ci95": [round(lo, 3), round(hi, 3)], "threshold": t,
                "wrong_id": sum(r["score"] >= t and r["found"] != r["expected"] for r in mine),
                "offset_ok": f"{sum(offs)}/{len(offs)}" if offs else "-"}
    neg_rows = [r for r in rows if r["kind"] in NEGATIVE]
    summary = {
        "partition": args.partition, "collection": size, "cases": len(cases),
        "negatives_left_out_as_twins": left_out if args.index else [],
        "index": str(args.index or "built from the partition"),
        "hashbits": index.table.hashbits,
        "density": index.density, "min_count": index.matcher.threshcount, "thresholds": limits,
        "false_alarms_full_length": sum(r["score"] >= limits[0] for r in neg_rows),
        "negatives": len(neg_rows), "negative_score_max": max(negatives[0]),
        "index_hashes": int(index.table.hashesperid.sum()), "classes": report}
    for key, c in report.items():
        print(f"{key:34s} {c['tpr']:5.3f} {c['ci95']}  n={c['n']:<4d} t>={c['threshold']:<3d}"
              f" wrong={c['wrong_id']} offsets {c['offset_ok']}")
    print({k: v for k, v in summary.items() if k != "classes"})
    target = (heldout_result(stage) if args.partition == "heldout"
              else OUT / f"_cache/landmark_dev{args.tag}.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({**summary, "rows": rows}, indent=1), encoding="utf-8")
    print("written:", target)


if __name__ == "__main__":
    main()
