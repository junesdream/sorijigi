"""Build and measure the production landmark index (stage B, audio/landmark.py).

    uv run --extra audio --extra audio-build python scripts/landmark_index.py build
    uv run --extra audio --extra audio-build python scripts/landmark_index.py measure
    uv run python scripts/landmark_index.py references     # only references.json of an index

`build` indexes the collection of the audio eval set (the tracks of the FMA pack whose license
label was checked: manifest items of role reference or distractor) from the shards in
data/audio_refs/_cache and saves it to data/audio_landmark/ (git-ignored: it is derived from audio).
`build --all-shards` indexes every track of the local shards instead, for a scale measurement only
(unchecked labels: use another --out, never the production folder). `build --collection
data/audio_pack/collection.json --hashbits 21` indexes the whole pack after its license audit
(scripts/pack_collection.py). `measure` loads an index in a
fresh process and times queries: excerpts of indexed tracks (must be found) and of tracks that are
not indexed (must not). Results go to <index>/measure.json. Peak RSS is the process's own maximum.
"""

import argparse
import hashlib
import io
import json
import os
import resource
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf

HERE = Path(__file__).parent
BACKEND = HERE.parent
sys.path.insert(0, str(BACKEND / "src"))

from music_rights_agent.audio.constants import LANDMARK_FRAME_S, LANDMARK_HASHBITS  # noqa: E402
from music_rights_agent.audio.landmark import LandmarkIndex  # noqa: E402

SHARDS = BACKEND / "data/audio_refs/_cache/data"
MANIFEST = BACKEND / "data/audio_eval/manifest.json"
DEFAULT_OUT = BACKEND / "data/audio_landmark"
QUERY_SHARE = 40  # one track in 40 (by hash of its id) is also used as a query in `measure`
LENGTHS_S = (10, 30, 0)  # 0: the whole track


def rss_mb() -> int:
    """Peak resident memory of this process (macOS reports bytes, Linux kilobytes)."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (2**20 if sys.platform == "darwin" else 2**10))


def current_rss_mb() -> int:
    """Resident memory now, from `ps` (the peak above cannot tell what the index itself costs;
    pages the system has compressed are not counted, so on a busy 8 GB Mac it reads low)."""
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True,
                         text=True, check=True).stdout
    return round(int(out) / 2**10)


def pack_tracks(wanted: set[str] | None, keep: Callable[[str], bool] | None = None):
    """(id, wave, rate) of the shard tracks, one row group in memory at a time; only the wanted
    tracks (all if None) that `keep` accepts are decoded."""
    for shard in sorted(SHARDS.glob("train-*.parquet")):
        file = pq.ParquetFile(shard)
        for group in range(file.num_row_groups):
            for cell in file.read_row_group(group, columns=["audio"]).column("audio").to_pylist():
                track = "fma-" + cell["path"].split("_")[0]
                if (wanted is None or track in wanted) and (keep is None or keep(track)):
                    data, rate = sf.read(io.BytesIO(cell["bytes"]), dtype="float32",
                                         always_2d=True)
                    yield track, data.mean(axis=1), rate


def collection_ids() -> set[str]:
    items = json.loads(MANIFEST.read_text(encoding="utf-8"))["items"]
    return {i["id"] for i in items
            if i["role"] in ("reference", "distractor") and i["source"] == "fma"}


def pack_items(collection: Path) -> dict[str, dict]:
    return json.loads(collection.read_text(encoding="utf-8"))["items"]


def write_references(folder: Path, names: list[str], collection: Path | None = None) -> int:
    """`references.json` next to the index: title, artist, license and link of every indexed
    track the manifest (or the pack collection) describes, so the folder alone is what the audio
    worker needs."""
    wanted = set(names)
    if collection:
        fields = ("title", "artist", "license", "url")
        known = {k: {f: v[f] for f in fields} for k, v in pack_items(collection).items()
                 if k in wanted}
    else:
        items = json.loads(MANIFEST.read_text(encoding="utf-8"))["items"]
        known = {i["id"]: {"title": i["title"], "artist": i["artist"], "license": i["license"],
                           "url": i["page_url"]} for i in items if i["id"] in wanted}
    (folder / "references.json").write_text(json.dumps(known, indent=1), encoding="utf-8")
    return len(known)


def references(args: argparse.Namespace) -> None:
    names = json.loads((args.out / "index.json").read_text(encoding="utf-8"))["names"]
    print(f"{write_references(args.out, names, args.collection)} of {len(names)} tracks described")


def build(args: argparse.Namespace) -> None:
    wanted = (None if args.all_shards else set(pack_items(args.collection))
              if args.collection else collection_ids())
    index = LandmarkIndex(density=args.density, hashbits=args.hashbits)
    limit_s = 2**index.table.maxtimebits * LANDMARK_FRAME_S
    t0, seconds, too_long = time.time(), 0.0, []
    for n, (track, wave, rate) in enumerate(pack_tracks(wanted)):
        if len(wave) / rate >= limit_s:  # cannot be time-stamped whole: skipped and counted
            too_long.append(track)
            continue
        index.add(track, wave, rate)
        seconds += len(wave) / rate
        if n % 100 == 0:
            print(f"  {n} tracks  {time.time() - t0:.0f} s  {rss_mb()} MB", flush=True)
    built_s = time.time() - t0
    t0 = time.time()
    index.save(args.out)
    report = {
        "scope": "all local shards" if args.all_shards
        else f"pack collection ({args.collection})" if args.collection else "eval-set collection",
        "density": args.density, "audio_hours": round(seconds / 3600, 1),
        "skipped_longer_than_s": round(limit_s), "skipped": too_long,
        "build_s": round(built_s), "build_s_per_track": round(built_s / len(index.names), 2),
        "save_s": round(time.time() - t0, 1), "peak_rss_mb": rss_mb(),
        "disk_mb": round(sum(f.stat().st_size for f in args.out.iterdir()) / 2**20),
        **index.stats()}
    (args.out / "build.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    report["described"] = write_references(args.out, index.names, args.collection)
    print(report)


def spread(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {"median_s": round(statistics.median(ordered), 3),
            "p95_s": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 3)}


def is_query(track: str) -> bool:
    return int(hashlib.sha256(track.encode()).hexdigest(), 16) % QUERY_SHARE == 0


def queries(
    names: set[str], only: set[str] | None = None
) -> list[tuple[str, str, np.ndarray, int]]:
    """(kind, track, piece, rate): 10 s and 30 s pieces of every selected track, the whole track
    for the first 12 of each of indexed and unindexed (a whole track is 13 MB of float32)."""
    rng = np.random.default_rng(0)
    out, whole = [], {"indexed": 0, "unindexed": 0}

    def keep(track: str) -> bool:  # `only` limits the indexed tracks, not the unindexed ones
        return is_query(track) and (only is None or track in only or track not in names)

    for track, wave, rate in pack_tracks(None, keep):
        group = "indexed" if track in names else "unindexed"
        for length in LENGTHS_S:
            if length == 0 and whole[group] >= 12:
                continue
            n = length * rate
            start = int(rng.integers(0, max(1, len(wave) - n))) if length else 0
            piece = wave[start: start + n].copy() if length else wave
            if len(piece) >= n:
                kind = f"{group}_{length}s" if length else f"{group}_full"
                out.append((kind, track, piece, rate))
                whole[group] += length == 0
    return out


def measure(args: argparse.Namespace) -> None:
    names = set(json.loads((args.out / "index.json").read_text(encoding="utf-8"))["names"])
    before = current_rss_mb()  # the index is loaded first: what is read after it is not its cost
    t0 = time.time()
    index = LandmarkIndex.load(args.out)
    load_s = time.time() - t0
    after_load = current_rss_mb()
    only = None
    if args.same_queries_as:  # compare two indexes on the same indexed tracks
        other = json.loads((args.same_queries_as / "index.json").read_text(encoding="utf-8"))
        only = set(other["names"])
    pieces = queries(names, only)
    timings: dict[str, list[float]] = {}
    hits: dict[str, list[bool]] = {}
    strongest_unindexed = 0
    for kind, track, piece, rate in pieces:
        t0 = time.perf_counter()
        found = index.query(piece, rate, top=1)
        timings.setdefault(kind, []).append(time.perf_counter() - t0)
        if track in names:
            hits.setdefault(kind, []).append(bool(found) and found[0].reference_id == track)
        elif found:
            strongest_unindexed = max(strongest_unindexed, found[0].score)
    report = {
        "tracks": len(names), "load_s": round(load_s, 1), "rss_mb_before_load": before,
        "rss_mb_index_loaded": after_load, "rss_mb_after_queries": current_rss_mb(),
        "query": {k: {"n": len(v), **spread(v)} for k, v in sorted(timings.items())},
        "indexed_found": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(hits.items())},
        "strongest_unindexed_score": strongest_unindexed}
    (args.out / "measure.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("build")
    one.add_argument("--density", type=float, default=40.0)
    one.add_argument("--all-shards", action="store_true")
    one.add_argument("--hashbits", type=int, default=LANDMARK_HASHBITS)
    two = sub.add_parser("measure")
    two.add_argument("--same-queries-as", type=Path, default=None,
                     help="query only the indexed tracks that this other index also holds")
    three = sub.add_parser("references")
    for p in (one, two, three):
        p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    for p in (one, three):
        p.add_argument("--collection", type=Path, default=None,
                       help="the pack collection (scripts/pack_collection.py), not the eval set")
    args = parser.parse_args()
    {"build": build, "measure": measure, "references": references}[args.command](args)


if __name__ == "__main__":
    main()
