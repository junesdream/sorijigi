"""Evaluate stages D (harmony, Essentia) and E (melody, Basic Pitch) on the synthetic covers.

    cd backend && uv run --no-sync python evals/audio_cover_eval.py                  # dev
    cd backend && uv run --no-sync python evals/audio_cover_eval.py --partition heldout  # once

Every query is searched in the partition's collection (references and distractors; the covers'
parents are in it). Three ways: D (chroma alignment), E (melody interval alignment) and D+E (the
sum of the two scores of a reference, each read against what the other references score for the
query). A cover is found when the top reference is its parent and its score is above the limit.
**The limits are those of audio/constants.py (COVER_LIMITS_DEV)**, set from the dev negatives
before the held-out run: `--partition dev` prints the numbers to put there, `--partition heldout`
uses them unchanged (and, for reference, also reports the limit its own negatives would give).
A query is the first COVER_MAX_SECONDS of the audio. The held-out partition runs once (the guard of
audio_stats.py); the result is `data/audio_eval/heldout_runs/cover.json`. No model but Basic
Pitch's, no LLM. Features are cached in `data/audio_eval/_cache/cover_<partition>/`.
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

from music_rights_agent.audio import constants, cover, melody  # noqa: E402
from music_rights_agent.audio.spread import spread  # noqa: E402

NEGATIVE = ("negative", "negative_same_artist")
WAYS = ("D", "E", "D+E")
FALSE_ALARM = 0.01


def reference_index(partition: str, collection, reader):
    """The chroma and melody rows of the collection, built once and kept in the cache."""
    folder = OUT / f"_cache/cover_{partition}"
    if (folder / cover.INDEX_FILE).exists() and (folder / melody.INDEX_FILE).exists():
        return cover.CoverIndex.load(folder), melody.MelodyIndex.load(folder)
    harmony, tune, started = cover.CoverIndex(), melody.MelodyIndex(), time.time()
    for n, item in enumerate(collection):
        wave = reader.wave(item.id)
        harmony.add(item.id, cover.chroma(wave, RATE))
        tune.add(item.id, melody.intervals(melody.notes(wave, RATE)))
        if n % 20 == 0:
            print(f"  references {n}/{len(collection)}  {time.time() - started:.0f} s", flush=True)
    harmony.save(folder)
    tune.save(folder)
    return harmony, tune


def search(case: Case, reader, manifest, harmony, tune) -> dict:
    """One query through the three ways: the top five of each, and the parent's score and rank."""
    wave = aq.query_audio(case, reader, manifest.seed).wave
    wave = wave[: constants.COVER_MAX_SECONDS * RATE]
    t0 = time.time()
    raw_d = harmony.scores(cover.chroma(wave, RATE))
    seconds_d = time.time() - t0
    t0 = time.time()
    steps = melody.intervals(melody.notes(wave, RATE))
    raw_e = {n: melody.align(steps, r) for n, r in zip(tune.names, tune.rows, strict=True)}
    seconds_e = time.time() - t0
    z_d, z_e = spread(raw_d), spread(raw_e)
    both = {n: z_d[n] + z_e[n] for n in z_d}
    row = {"case": case.case_id, "kind": case.kind, "expected": case.expected,
           "seconds": {"D": round(seconds_d, 2), "E": round(seconds_e, 2)}}
    for way, z in (("D", z_d), ("E", z_e), ("D+E", both)):
        order = sorted(z, key=z.get, reverse=True)
        row[way] = {"top": [(n, round(z[n], 2)) for n in order[:5]],
                    "rank": order.index(case.expected) + 1 if case.expected in z else 0,
                    "expected_z": round(z[case.expected], 2) if case.expected in z else None}
    return row


def limit_of(scores: list[float]) -> float:
    """The z that at most FALSE_ALARM of the negatives exceed."""
    ranked = sorted(scores, reverse=True)
    return ranked[int(FALSE_ALARM * len(ranked))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--partition", choices=["dev", "heldout"], default="dev")
    args = parser.parse_args()
    refuse_heldout_unless_allowed(args.partition, "cover")
    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle) if r["partition"] == args.partition
                 and r["kind"] in ("cover_synth", *NEGATIVE)]
    collection = [i for i in manifest.items if i.partition == args.partition and i.in_collection
                  and i.source == "fma"]
    reader = aio.Reader(manifest, {i.id for i in collection} | aq.wanted_ids(cases))
    items = manifest.by_id()
    harmony, tune = reference_index(args.partition, collection, reader)
    print(f"collection {len(collection)}, {len(cases)} queries", flush=True)

    cache = OUT / f"_cache/cover_{args.partition}_rows.json"
    done = json.loads(cache.read_text()) if cache.exists() else {}
    for n, case in enumerate(cases):
        if case.case_id not in done:
            done[case.case_id] = search(case, reader, manifest, harmony, tune)
            cache.write_text(json.dumps(done), encoding="utf-8")
        if n % 20 == 0:
            print(f"  queries {n}/{len(cases)}", flush=True)
    rows = [done[c.case_id] | {"artist": items[c.query].artist_id, "genre": c.stratum,
                               "variant": (items[c.query].synthetic.variant
                                           if items[c.query].synthetic else "")} for c in cases]
    report = summarise(rows, args.partition)
    print(json.dumps(report, indent=1))
    target = (heldout_result("cover") if args.partition == "heldout"
              else OUT / "_cache/cover_dev_report.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({**report, "rows": rows}, indent=1), encoding="utf-8")
    print("written:", target)


def summarise(rows: list[dict], partition: str) -> dict:
    covers = [r for r in rows if r["kind"] == "cover_synth"]
    negatives = [r for r in rows if r["kind"] in NEGATIVE]
    fixed = constants.COVER_LIMITS_DEV if partition == "heldout" else None
    rng = np.random.default_rng(0)
    report: dict = {"partition": partition, "covers": len(covers), "negatives": len(negatives),
                    "mean_seconds_per_query": {
                        w: round(float(np.mean([r["seconds"][w] for r in rows])), 2)
                        for w in ("D", "E")}, "ways": {}}
    for way in WAYS:
        own = limit_of([r[way]["top"][0][1] for r in negatives])
        used = fixed[way] if fixed else own
        found = [r[way]["rank"] == 1 and r[way]["expected_z"] > used for r in covers]
        alarms = [r[way]["top"][0][1] > used for r in negatives]
        high = used + constants.COVER_HIGH_MARGIN
        lo, hi = interval([(r["artist"], f) for r, f in zip(covers, found, strict=True)], rng)
        by_variant = defaultdict(list)
        for r, f in zip(covers, found, strict=True):
            by_variant[r["variant"]].append(f)
        by_genre = defaultdict(list)
        for r, a in zip(negatives, alarms, strict=True):
            by_genre[r["genre"]].append(a)
        report["ways"][way] = {
            "limit_used": round(used, 2), "limit_of_these_negatives": round(own, 2),
            "tpr": round(sum(found) / len(found), 3), "ci95_artists": [round(lo, 3), round(hi, 3)],
            "top1": sum(r[way]["rank"] == 1 for r in covers),
            "median_rank": float(np.median([r[way]["rank"] for r in covers])),
            "by_variant": {v: f"{sum(x)}/{len(x)}" for v, x in sorted(by_variant.items())},
            "false_alarms": f"{sum(alarms)}/{len(alarms)}",
            "false_alarms_high_band": sum(r[way]["top"][0][1] > high for r in negatives),
            "false_alarms_by_genre": {g: f"{sum(x)}/{len(x)}" for g, x in sorted(by_genre.items())
                                      if sum(x)},
            "best_negative_z": round(max(r[way]["top"][0][1] for r in negatives), 2)}
    return report


if __name__ == "__main__":
    main()
