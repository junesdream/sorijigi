"""Build the reference set of stage G (CLAP style) from the landmark index: data/audio_style/.

    cd backend && uv run --no-sync python scripts/style_refs.py build
    cd backend && uv run --no-sync python -m music_rights_agent.audio.refs --style  # into Chroma

Stage G searches the same tracks as stage B, so a hint of one can be compared with the other:
every track of `<landmark>/references.json` (title, artist, license, link) is decoded from the
cached FMA shards (data/audio_refs/_cache, git-ignored; no audio is written) and embedded with
the pinned CLAP revision. Writes manifest.json, embeddings.npy (float16: the file is committed
and the scores are shown with two decimals) and mean.npy. The licenses were checked against
FMA's own metadata when the eval set was built (`license_check: fma_metadata`), not by opening
every page like the 28 references of full mode (data/audio_refs, unchanged).
Re-run it after the landmark index changes, then measure the bands again
(evals/audio_style_eval.py). `--collection data/audio_pack/collection.json --out
data/audio_style_pack` embeds the whole audited pack (scripts/pack_collection.py) instead.
"""

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import landmark_index as li  # noqa: E402  (shard reader and eval manifest of the index build)

from music_rights_agent.audio.constants import MODEL_ID, MODEL_REVISION  # noqa: E402
from music_rights_agent.audio.embed import embed_waveform  # noqa: E402
from music_rights_agent.audio.similarity import reference_mean  # noqa: E402
from music_rights_agent.schemas.audio import AudioRef, AudioRefManifest  # noqa: E402

LANDMARK = Path("data/audio_landmark")
OUT = Path("data/audio_style")


def build(args: argparse.Namespace) -> None:
    source = args.collection or args.landmark / "references.json"
    described = json.loads(source.read_text(encoding="utf-8"))
    if args.collection:  # the pack collection: the same fields under "items"
        described = described["items"]
    eval_set = json.loads(li.MANIFEST.read_text(encoding="utf-8"))
    created, fma = eval_set.get("created", ""), eval_set["sources"]["fma"]
    order, rows = [], {}
    if args.reuse and (args.reuse / "manifest.json").exists():  # same model: keep what is done
        old = AudioRefManifest.model_validate_json(
            (args.reuse / "manifest.json").read_text(encoding="utf-8"))
        if old.model_revision == MODEL_REVISION:
            vectors = np.load(args.reuse / "embeddings.npy").astype(np.float32)
            rows = {t.id: vectors[i] for i, t in enumerate(old.tracks) if t.id in described}
    t0 = time.time()
    todo = set(described) - set(rows)
    for n, (track, wave, rate) in enumerate(li.pack_tracks(todo)):
        rows[track] = embed_waveform(wave, rate)
        order.append(track)
        if n % 100 == 0:
            print(f"  {n}/{len(todo)}  {time.time() - t0:.0f} s", flush=True)
    missing = sorted(set(described) - set(rows))
    if missing:
        raise SystemExit(f"{len(missing)} described tracks are not in the shards: {missing[:5]}")
    order = sorted(rows)
    tracks = [
        AudioRef(
            id=track, fma_id=int(track.removeprefix("fma-")), title=described[track]["title"],
            artist=described[track]["artist"], license=described[track]["license"],
            url=described[track]["url"], verified=True,
            verified_at=date.fromisoformat(created) if created else None,
            license_check="fma_metadata", role="reference")
        for track in order
    ]
    embeddings = np.stack([rows[t] for t in order]).astype(np.float32)
    manifest = AudioRefManifest(
        model_id=MODEL_ID, model_revision=MODEL_REVISION, created=date.today(), tracks=tracks,
        dataset={"repo": fma["dataset"], "revision": fma["revision"],
                 "from": str(source)})
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "manifest.json").write_text(manifest.model_dump_json(indent=1), encoding="utf-8")
    np.save(args.out / "embeddings.npy", embeddings.astype(np.float16))
    np.save(args.out / "mean.npy", reference_mean(embeddings).astype(np.float32))
    print(f"{len(tracks)} references in {time.time() - t0:.0f} s -> {args.out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="embed every track of the landmark index")
    b.add_argument("--landmark", type=Path, default=LANDMARK)
    b.add_argument("--out", type=Path, default=OUT)
    b.add_argument("--reuse", type=Path, default=None,
                   help="a built set whose embeddings are kept (same model revision)")
    b.add_argument("--collection", type=Path, default=None,
                   help="data/audio_pack/collection.json instead of the index's references.json")
    args = parser.parse_args()
    build(args)


if __name__ == "__main__":
    main()
