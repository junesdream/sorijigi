"""Freeze the audio eval set, and check later that it was not touched.

  uv run python evals/audio_set_freeze.py freeze          # writes data/audio_eval/FREEZE.json
  uv run python evals/audio_set_freeze.py verify [--audio]  # --audio also re-hashes the audio

The freeze file holds the SHA-256 of manifest.json, cases.csv, bars.json and of the code that
made them, the counts per partition, and one hash over the audio hashes of all items. The same
rule as the retrieval experiment: the freeze is committed before any stage is run on the held-out
partition; a stage run is only valid if `verify` passes.
"""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from audio_set_schema import Manifest  # noqa: E402

OUT = HERE.parent / "data/audio_eval"
FREEZE = OUT / "FREEZE.json"
FILES = ["manifest.json", "cases.csv", "bars.json"]
CODE = sorted(p.name for p in HERE.glob("audio_set_*.py") if p.name != Path(__file__).name)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audio_digest(manifest: Manifest) -> str:
    items = sorted(manifest.items, key=lambda i: i.id)
    lines = "\n".join(f"{i.id} {i.audio.sha256}" for i in items)
    return hashlib.sha256(lines.encode()).hexdigest()


def describe() -> dict:
    manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text(encoding="utf-8"))
    with (OUT / "cases.csv").open(encoding="utf-8", newline="") as handle:
        kinds = Counter((row["kind"], row["partition"]) for row in csv.DictReader(handle))
    return {
        "files": {name: sha(OUT / name) for name in FILES},
        "code": {name: sha(HERE / name) for name in CODE},
        "audio_digest": audio_digest(manifest),
        "items": dict(Counter(f"{i.source}/{i.role}/{i.partition}" for i in manifest.items)),
        "cases": {f"{kind}/{part}": n for (kind, part), n in sorted(kinds.items())},
        "seed": manifest.seed,
    }


def verify_audio(manifest: Manifest) -> list[str]:
    """Items whose audio is missing or changed. FMA audio is read from the shard it came from."""
    import pyarrow.parquet as pq

    bad: list[str] = []
    shards = HERE.parent / "data/audio_refs/_cache/data"
    wanted: dict[str, dict[str, str]] = {}
    for item in manifest.items:
        if item.audio.kind == "file":
            path = OUT / item.audio.ref
            if not path.exists() or sha(path) != item.audio.sha256:
                bad.append(item.id)
        else:
            shard, path_in = item.audio.ref.split("#")
            wanted.setdefault(shard, {})[path_in] = item.id
    for shard, paths in wanted.items():
        file = pq.ParquetFile(shards / shard)
        for g in range(file.num_row_groups):
            table = file.read_row_group(g, columns=["audio"]).column("audio").to_pylist()
            for cell in table:
                if cell["path"] in paths:
                    item = next(i for i in manifest.items if i.id == paths[cell["path"]])
                    if hashlib.sha256(cell["bytes"]).hexdigest() != item.audio.sha256:
                        bad.append(item.id)
    return bad


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["freeze", "verify"])
    parser.add_argument("--audio", action="store_true")
    args = parser.parse_args()
    now = describe()
    if args.command == "freeze":
        FREEZE.write_text(json.dumps({"frozen": str(date.today()), **now}, indent=1) + "\n",
                          encoding="utf-8")
        print("frozen:", FREEZE.relative_to(HERE.parent.parent))
        return
    old = json.loads(FREEZE.read_text(encoding="utf-8"))
    changed = [k for k in ("files", "code", "audio_digest", "items", "cases", "seed")
               if old[k] != now[k]]
    if args.audio:
        manifest = Manifest.model_validate_json((OUT / "manifest.json").read_text("utf-8"))
        bad = verify_audio(manifest)
        print("audio files changed or missing:", bad or "none")
        changed += ["audio"] if bad else []
    print("FREEZE OK" if not changed else f"FREEZE BROKEN: {changed}")
    sys.exit(1 if changed else 0)


if __name__ == "__main__":
    main()
