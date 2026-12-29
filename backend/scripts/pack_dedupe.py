"""Find pack tracks that are the same recording as a track of the eval set, under another FMA id.

    cd backend && uv run --no-sync python scripts/pack_dedupe.py
    then: scripts/pack_collection.py (drops them) and scripts/landmark_index.py build again

FMA holds some recordings twice (an album uploaded again, a track on a compilation). In the pack
index such a twin turns an eval negative into a hit and a copy of a reference into a "wrong
reference" one, and the frozen set's numbers would mean nothing. Every FMA track of the eval set
(references, distractors, queries) is queried whole against a built pack index; another id that
lines up with at least SAME_RECORDING aligned hashes is listed in data/audio_pack/duplicates.json
with both titles, so the list can be read. Unrelated tracks of the dev set reached at most 23 in
the pack index and the twins found there 3,472 to 10,333: the rule has a wide margin on both
sides. Duplicates inside the pack (two pack tracks, neither in the eval set) are not removed.
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import landmark_index as li  # noqa: E402

from music_rights_agent.audio.landmark import LandmarkIndex  # noqa: E402

SAME_RECORDING = 200  # aligned hashes; see the docstring for the margin
OUT = HERE.parent / "data/audio_pack/duplicates.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--index", type=Path, default=HERE.parent / "data/audio_landmark_pack")
    args = parser.parse_args()
    items = {i["id"]: i for i in json.loads(li.MANIFEST.read_text(encoding="utf-8"))["items"]
             if i["source"] == "fma"}
    pack = li.pack_items(HERE.parent / "data/audio_pack/collection.json")
    index = LandmarkIndex.load(args.index)
    twins, t0 = [], time.time()
    for n, (track, wave, rate) in enumerate(li.pack_tracks(set(items))):
        for match in index.query(wave, rate, top=5):
            if match.reference_id != track and match.score >= SAME_RECORDING:
                other = pack.get(match.reference_id, {})
                twins.append({"eval_id": track, "eval_role": items[track]["role"],
                              "eval": f"{items[track]['artist']} | {items[track]['title']}",
                              "pack_id": match.reference_id, "score": match.score,
                              "pack": f"{other.get('artist')} | {other.get('title')}"})
        if n % 100 == 0:
            print(f"  {n}/{len(items)}  {time.time() - t0:.0f} s  twins {len(twins)}", flush=True)
    OUT.write_text(json.dumps({"rule": f">= {SAME_RECORDING} aligned hashes",
                               "index": str(args.index), "twins": twins}, indent=1),
                   encoding="utf-8")
    print(f"{len(twins)} twins of {len({t['eval_id'] for t in twins})} eval tracks -> {OUT}")


if __name__ == "__main__":
    main()
