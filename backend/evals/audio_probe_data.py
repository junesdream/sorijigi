"""Data of the AI-detector probe (stage F v2): full-quality human clips and more Suno tracks.

    cd backend && uv run --no-sync python evals/audio_probe_data.py suno   # download, hash-checked
    cd backend && uv run --no-sync python evals/audio_probe_data.py fma    # list licensed clips

Why: the frozen set's human tracks are 16 kHz MP3s at 24 kbps and its Suno tracks 48 kHz at about
190 kbps, so a detector can tell them apart by bandwidth alone (docs/evaluation/audio_detector.md,
section 4). Here both sides are full bandwidth:

- **Human:** FMA's `fma_small.zip` (8,000 clips of 30 s in their original MP3 quality, from the
  FMA dataset of Defferrard et al.; its SHA-1 is published in the dataset README and checked).
  Only clips whose license in FMA's own metadata is CC BY, CC0 or public domain (no NC, ND, SA)
  are listed. The split follows the artist: `partition_of(artist)` of the frozen set, so an
  artist is in the same partition here and there.
- **AI:** the tracks of the Suno CC BY dataset the frozen set did **not** take (same repository
  and pinned revision as evals/audio_set_suno.py, LFS hash checked). They only train; the test
  stays the frozen held-out Suno tracks. All are by one creator: tracks, not creators, are split.

Writes data/audio_eval/_cache/probe/{fma_clips.json,suno_train.json}; audio stays in the cache
(git-ignored) and is never committed.
"""

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import httpx

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import audio_set_suno as suno  # noqa: E402
from audio_set_fma import read_fma_metadata  # noqa: E402
from audio_set_schema import partition_of  # noqa: E402
from audio_stats import OUT  # noqa: E402

CACHE = OUT / "_cache"
PROBE = CACHE / "probe"
FMA_ZIP = CACHE / "fma_full_quality/fma_small.zip"
FMA_ZIP_SHA1 = "ade154f733639d52e35e32f5593efe5be76c6d70"  # mdeff/fma README
SUNO_TRAIN = CACHE / "suno_train"


def allowed(fma_text: str) -> str | None:
    """The license family when FMA's text allows commercial reuse with attribution at most."""
    text = fma_text.casefold()
    if any(w in text for w in ("noncommercial", "sharealike", "noderiv", "non-commercial")):
        return None
    if "attribution" in text:
        return "CC BY"
    if "cc0" in text or "zero" in text:
        return "CC0"
    if "public domain" in text:
        return "PD"
    return None


def fma(_: argparse.Namespace) -> None:
    digest = hashlib.sha1()  # noqa: S324 - the published checksum is SHA-1
    with FMA_ZIP.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 24), b""):
            digest.update(block)
    if digest.hexdigest() != FMA_ZIP_SHA1:
        sys.exit("fma_small.zip does not match the published SHA-1")
    with zipfile.ZipFile(FMA_ZIP) as z:
        members = [n for n in z.namelist() if n.endswith(".mp3")]
    ids = {int(Path(n).stem): n for n in members}
    meta = read_fma_metadata(CACHE / "fma_metadata.zip", set(ids))
    clips, skipped = [], {"license": 0, "no artist": 0, "spoken": 0}
    for track, member in sorted(ids.items()):
        m = meta.get(track)
        if not m or not m["artist_id"]:
            skipped["no artist"] += 1
            continue
        family = allowed(m["license"])
        if family is None:
            skipped["license"] += 1
        elif m["genre"] == "Spoken":
            skipped["spoken"] += 1
        else:
            artist = f"fma:{m['artist_id']}"
            clips.append({"id": f"fmaq-{track:06d}", "member": member, "artist_id": artist,
                          "genre": m["genre"], "license": m["license"], "family": family,
                          "partition": partition_of(artist)})
    PROBE.mkdir(parents=True, exist_ok=True)
    (PROBE / "fma_clips.json").write_text(json.dumps(
        {"zip_sha1": FMA_ZIP_SHA1, "members": len(members), "skipped": skipped, "clips": clips},
        indent=1), encoding="utf-8")
    parts = {p: sum(c["partition"] == p for c in clips) for p in ("dev", "heldout")}
    print(f"{len(clips)} licensed clips of {len(members)}, skipped {skipped}, {parts}")


def suno_extra(_: argparse.Namespace) -> None:
    frozen = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))["items"]
    taken = {i["audio"]["ref"].rsplit("/", 1)[-1].removesuffix(".mp3")
             for i in frozen if i["source"] == "suno_cc"}
    tracks = []
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        rows, hashes = suno.index(client)
        pool = [r for r in rows if r["status"] == "complete" and r["id"] not in taken
                and suno.MIN_S <= float(r["duration"] or 0) <= suno.MAX_S
                and r["file_name"] in hashes]
        for n, row in enumerate(pool):
            path = suno.download(client, row, hashes[row["file_name"]], SUNO_TRAIN)
            if path is not None:
                tracks.append({"id": f"sunot-{row['id'][:8]}", "file": str(path.relative_to(OUT)),
                               "version": row["major_model_version"], "model": row["model_name"],
                               "instrumental": row["is_instrumental"]})
            if n % 50 == 0:
                print(f"  {n}/{len(pool)}", flush=True)
    PROBE.mkdir(parents=True, exist_ok=True)
    (PROBE / "suno_train.json").write_text(json.dumps(
        {"repo": suno.REPO, "revision": suno.REVISION, "excluded_frozen": len(taken),
         "tracks": tracks}, indent=1), encoding="utf-8")
    print(f"{len(tracks)} of {len(pool)} extra Suno tracks")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["fma", "suno"])
    args = parser.parse_args()
    {"fma": fma, "suno": suno_extra}[args.command](args)


if __name__ == "__main__":
    main()
