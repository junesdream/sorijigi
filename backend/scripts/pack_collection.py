"""The reference collection of the whole FMA commercial pack: data/audio_pack/collection.json.

    cd backend && uv run --no-sync python scripts/pack_collection.py

Every shard of the pinned pack (data/audio_refs/_cache/data, git-ignored) goes through the same
license audit as the eval set (evals/audio_set_fma.py `candidates`: an allowed label that agrees
with FMA's own license text, title/artist/link present, music not spoken word, 60-600 s). From
the tracks that pass, the eval set's own tracks that are **not** in its collection (its queries
and negatives) are removed: a negative that sits in the index would turn into a hit and the
numbers of the frozen set would mean nothing. Its references and distractors stay. The same
holds for a twin, the same recording under another FMA id: data/audio_pack/duplicates.json
(scripts/pack_dedupe.py, after a first index build) lists them, and they are dropped too (unless
the twin is itself an eval-set track: then it is reported). The result lists every track with
title, artist, license and link, which the index build
(scripts/landmark_index.py build --collection) and stage G (scripts/style_refs.py) use.
No audio is decoded here; FMA's metadata is the zip in data/audio_eval/_cache.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
BACKEND = HERE.parent
sys.path.insert(0, str(BACKEND / "evals"))
sys.path.insert(0, str(BACKEND / "src"))

import audio_set_fma as fma  # noqa: E402

SHARDS = BACKEND / "data/audio_refs/_cache/data"
EVAL_MANIFEST = BACKEND / "data/audio_eval/manifest.json"
METADATA_ZIP = BACKEND / "data/audio_eval/_cache/fma_metadata.zip"
OUT = BACKEND / "data/audio_pack/collection.json"
DUPLICATES = BACKEND / "data/audio_pack/duplicates.json"
SHARD_COUNT = 13


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    shards = sorted(SHARDS.glob("train-*-of-00013.parquet"))
    if len(shards) != SHARD_COUNT:
        sys.exit(f"{len(shards)} of {SHARD_COUNT} shards in {SHARDS}: fetch the rest first")
    found, stats = fma.candidates(shards, METADATA_ZIP)
    items = json.loads(EVAL_MANIFEST.read_text(encoding="utf-8"))["items"]
    kept_out = {i["id"] for i in items
                if i["source"] == "fma" and i["role"] not in ("reference", "distractor")}
    in_eval = {i["id"] for i in items if i["source"] == "fma"} - kept_out
    twins = set()
    if DUPLICATES.exists():
        twins = {t["pack_id"] for t in json.loads(DUPLICATES.read_text(encoding="utf-8"))["twins"]
                 if t["pack_id"] not in in_eval}
    tracks, dropped = {}, Counter()
    for c in found:
        track = f"fma-{c.fma_id:06d}"
        if track in kept_out:
            dropped["eval-set query or negative"] += 1
            continue
        if track in twins:
            dropped["same recording as an eval-set track (duplicates.json)"] += 1
            continue
        tracks[track] = {"title": c.title, "artist": c.artist, "license": c.license,
                         "url": c.url, "artist_id": c.artist_id, "genre": c.genre,
                         "shard": c.shard}
    missing = sorted(in_eval - set(tracks))
    report = {
        "dataset": fma.PACK_REPO, "revision": fma.PACK_REVISION, "shards": len(shards),
        "audit": stats, "removed": dict(dropped), "tracks": len(tracks),
        "artists": len({t["artist_id"] for t in tracks.values()}),
        "eval_collection_missing": missing,
        "licenses": dict(Counter(t["license"] for t in tracks.values()).most_common()),
        "genres": dict(Counter(t["genre"] for t in tracks.values()).most_common())}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({**report, "items": tracks}, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
