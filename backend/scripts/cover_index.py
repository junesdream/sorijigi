"""Build the production index of stages D and E: the chroma and the melody of every reference.

    cd backend && uv run --no-sync python scripts/cover_index.py build [--no-melody]
    cd backend && uv run --no-sync python scripts/cover_index.py references

`build` indexes the collection of the audio eval set (as scripts/landmark_index.py does: the tracks
of the FMA pack whose license label was checked) from the shards in data/audio_refs/_cache and
saves `cover.json` + `chroma.npz` (stage D), `melody.json` + `melody.npz` (stage E, unless
`--no-melody`) and `references.json` (title, artist, license, link) to data/audio_cover/
(git-ignored: derived from audio). The chroma is about 10 KB per track and the melody rows are
smaller, but Basic Pitch takes a few seconds per track (about 5.7 s with it, in a smoke test).
Needs the `audio-cover` and `audio-synth` extras and basic-pitch (scripts/setup_audio.sh).
`--limit N` indexes only the first N tracks, for a smoke test.
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
BACKEND = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BACKEND / "src"))

from landmark_index import collection_ids, pack_tracks, write_references  # noqa: E402

from music_rights_agent.audio import cover, melody  # noqa: E402

DEFAULT_OUT = BACKEND / "data/audio_cover"


def references(args: argparse.Namespace) -> None:
    names = json.loads((args.out / "cover.json").read_text(encoding="utf-8"))["names"]
    print(f"{write_references(args.out, names)} of {len(names)} tracks described")


def build(args: argparse.Namespace) -> None:
    harmony, tune, started = cover.CoverIndex(), melody.MelodyIndex(), time.time()
    for n, (track, wave, rate) in enumerate(pack_tracks(collection_ids())):
        if args.limit and n >= args.limit:  # a smoke test, not an index
            break
        harmony.add(track, cover.chroma(wave, rate))
        if not args.no_melody:
            tune.add(track, melody.intervals(melody.notes(wave, rate)))
        if n % 20 == 0:
            print(f"  {n} tracks  {time.time() - started:.0f} s", flush=True)
    harmony.save(args.out)
    if not args.no_melody:
        tune.save(args.out)
    described = write_references(args.out, harmony.names)
    report = {"tracks": len(harmony.names), "described": described,
              "melody": not args.no_melody, "build_s": round(time.time() - started),
              "disk_mb": round(sum(f.stat().st_size for f in args.out.iterdir()) / 2**20, 1)}
    (args.out / "build.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(report)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("build")
    one.add_argument("--no-melody", action="store_true")
    one.add_argument("--limit", type=int, default=0, help="only the first N tracks (a smoke test)")
    two = sub.add_parser("references")
    for p in (one, two):
        p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    {"build": build, "references": references}[args.command](args)


if __name__ == "__main__":
    main()
