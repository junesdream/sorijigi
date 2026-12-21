"""Stage D v2: Discogs-VINet (neural cover model) on the synthetic covers, against Essentia.

    cd backend && uv run --no-sync python evals/audio_vinet_eval.py                   # dev
    cd backend && uv run --no-sync python evals/audio_vinet_eval.py --partition heldout   # once

Same cases, collection and rule as evals/audio_cover_eval.py (stage D, Essentia), so the numbers
sit side by side: every synthetic cover and every negative is searched in the partition's
collection; a cover is found when its parent is the top reference and its score is above the
limit; the limit is the score that at most 1 % of the negatives exceed. Four ways: `track` (cosine
of the two track embeddings), `chunk` (the best cosine over 60 s chunks of the reference, every
30 s), each raw or as z against the other references (audio/spread.py, as D does).
**The way and its limit are chosen on dev and written to audio/constants.py (VINET_WAY,
VINET_LIMIT_DEV) before the held-out run**, which uses them unchanged and also reports the limit
its own negatives would give. Held-out runs once (`heldout_runs/cover_vinet.json`). Bar: stage D's
(TPR >= 60 % on the held-out synthetic covers at <= 1 % false alarms, no "high" band on a
negative). The references' embeddings are cached in data/audio_eval/_cache/vinet_<partition>/.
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

from music_rights_agent.audio import constants, vinet  # noqa: E402
from music_rights_agent.audio.spread import spread  # noqa: E402

NEGATIVE = ("negative", "negative_same_artist")
WAYS = ("track", "chunk", "track_z", "chunk_z")
FALSE_ALARM = 0.01
HIGH_MARGIN = {"track": 0.1, "chunk": 0.1, "track_z": constants.COVER_HIGH_MARGIN,
               "chunk_z": constants.COVER_HIGH_MARGIN}  # "high" from this far above the limit


def references(partition: str, collection, reader) -> tuple[list[str], np.ndarray, list]:
    folder = OUT / f"_cache/vinet_{partition}"
    if (folder / "track.npy").exists():
        names = json.loads((folder / "names.json").read_text(encoding="utf-8"))
        chunks = np.load(folder / "chunks.npz", allow_pickle=False)
        return names, np.load(folder / "track.npy"), [chunks[n] for n in names]
    names, tracks, chunks, t0 = [], [], [], time.time()
    for n, item in enumerate(collection):
        wave = reader.wave(item.id)
        names.append(item.id)
        tracks.append(vinet.embed(wave, RATE))
        chunks.append(vinet.embed_chunks(wave, RATE))
        if n % 20 == 0:
            print(f"  references {n}/{len(collection)}  {time.time() - t0:.0f} s", flush=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "names.json").write_text(json.dumps(names), encoding="utf-8")
    np.save(folder / "track.npy", np.stack(tracks))
    np.savez(folder / "chunks.npz", **dict(zip(names, chunks, strict=True)))
    return names, np.stack(tracks), chunks


def search(case: Case, reader, manifest, names, tracks, chunks) -> dict:
    wave = aq.query_audio(case, reader, manifest.seed).wave[: constants.COVER_MAX_SECONDS * RATE]
    t0 = time.time()
    query = vinet.embed(wave, RATE)
    raw = {"track": dict(zip(names, (tracks @ query).tolist(), strict=True)),
           "chunk": {n: float((c @ query).max()) for n, c in zip(names, chunks, strict=True)}}
    raw["track_z"], raw["chunk_z"] = spread(raw["track"]), spread(raw["chunk"])
    row = {"case": case.case_id, "kind": case.kind, "expected": case.expected,
           "seconds": round(time.time() - t0, 2)}
    for way in WAYS:
        order = sorted(raw[way], key=raw[way].get, reverse=True)
        row[way] = {"top": [(n, round(raw[way][n], 4)) for n in order[:5]],
                    "rank": order.index(case.expected) + 1 if case.expected in raw[way] else 0,
                    "expected": round(raw[way][case.expected], 4)
                    if case.expected in raw[way] else None}
    return row


def limit_of(scores: list[float]) -> float:
    ranked = sorted(scores, reverse=True)
    return ranked[int(FALSE_ALARM * len(ranked))]


def summarise(rows: list[dict], partition: str) -> dict:
    covers = [r for r in rows if r["kind"] == "cover_synth"]
    negatives = [r for r in rows if r["kind"] in NEGATIVE]
    rng = np.random.default_rng(0)
    ways = (constants.VINET_WAY,) if partition == "heldout" else WAYS
    report: dict = {"partition": partition, "covers": len(covers), "negatives": len(negatives),
                    "model": vinet.revision(), "ways": {}}
    for way in ways:
        own = limit_of([r[way]["top"][0][1] for r in negatives])
        used = constants.VINET_LIMIT_DEV if partition == "heldout" else own
        found = [r[way]["rank"] == 1 and r[way]["expected"] > used for r in covers]
        alarms = [r[way]["top"][0][1] > used for r in negatives]
        lo, hi = interval([(r["artist"], f) for r, f in zip(covers, found, strict=True)], rng)
        by_variant = defaultdict(list)
        for r, f in zip(covers, found, strict=True):
            by_variant[r["variant"]].append(f)
        report["ways"][way] = {
            "limit_used": round(used, 4), "limit_of_these_negatives": round(own, 4),
            "tpr": round(sum(found) / len(found), 3), "ci95_artists": [round(lo, 3), round(hi, 3)],
            "top1": sum(r[way]["rank"] == 1 for r in covers),
            "median_rank": float(np.median([r[way]["rank"] for r in covers])),
            "by_variant": {v: f"{sum(x)}/{len(x)}" for v, x in sorted(by_variant.items())},
            "false_alarms": f"{sum(alarms)}/{len(alarms)}",
            "false_alarms_high_band": sum(r[way]["top"][0][1] > used + HIGH_MARGIN[way]
                                          for r in negatives),
            "best_negative": round(max(r[way]["top"][0][1] for r in negatives), 4)}
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--partition", choices=["dev", "heldout"], default="dev")
    args = parser.parse_args()
    refuse_heldout_unless_allowed(args.partition, "cover_vinet")
    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = [Case(**r) for r in csv.DictReader(handle) if r["partition"] == args.partition
                 and r["kind"] in ("cover_synth", *NEGATIVE)]
    collection = [i for i in manifest.items if i.partition == args.partition and i.in_collection
                  and i.source == "fma"]
    reader = aio.Reader(manifest, {i.id for i in collection} | aq.wanted_ids(cases))
    items = manifest.by_id()
    names, tracks, chunks = references(args.partition, collection, reader)
    print(f"collection {len(names)}, {len(cases)} queries", flush=True)
    rows = []
    for n, case in enumerate(cases):
        rows.append(search(case, reader, manifest, names, tracks, chunks)
                    | {"artist": items[case.query].artist_id, "genre": case.stratum,
                       "variant": (items[case.query].synthetic.variant
                                   if items[case.query].synthetic else "")})
        if n % 50 == 0:
            print(f"  queries {n}/{len(cases)}", flush=True)
    report = summarise(rows, args.partition)
    print(json.dumps(report, indent=1))
    target = (heldout_result("cover_vinet") if args.partition == "heldout"
              else OUT / "_cache/vinet_dev_report.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({**report, "rows": rows}, indent=1), encoding="utf-8")
    print("written:", target)


if __name__ == "__main__":
    main()
