"""Build the audio reference collection: data/audio_refs/{manifest.json,embeddings.npy,mean.npy}.

    uv sync --extra audio --extra audio-build
    uv run python scripts/build_audio_refs.py
    uv run python -m music_rights_agent.audio.refs      # then load them into Chroma

Downloads ONE shard (~450 MB) of the FMA commercial-only pack on Hugging Face into
data/audio_refs/_cache (git-ignored; audio is never copied anywhere else or committed). Keeps
tracks with an allowed license and a non-empty url, embeds a random pool (one track per artist),
picks the references by farthest-point sampling in embedding space (variety) and the held-out
tracks as the non-references most similar to a reference (hard negatives). The pack has no genre
column, so similarity in embedding space stands in for "same genre". Then opens each track's FMA
page and records whether it was reachable and names the track (never fails the build).
"""

import argparse
import html
import io
import json
import random
import time
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download

from music_rights_agent.audio.constants import MODEL_ID, MODEL_REVISION
from music_rights_agent.audio.embed import embed_file
from music_rights_agent.audio.refs import searchable
from music_rights_agent.audio.similarity import centered_scores, reference_mean
from music_rights_agent.schemas.audio import ALLOWED_LICENSES, AudioRef, AudioRefManifest

REPO = "benjamin-paine/free-music-archive-commercial-16khz-full"
# Pinned dataset commit, so the same shard gives the same tracks.
REPO_REVISION = "4fad7a587e80adca671184bd017d1d6ae8ea9a1d"
OUT = Path("data/audio_refs")
META_COLUMNS = ["title", "url", "artist", "album_title", "license", "copyright"]
UA = {"User-Agent": "music-rights-agent-audio-refs/0.1 (license verification)"}


def read_metadata(shard: Path) -> tuple[pq.ParquetFile, list[dict]]:
    file = pq.ParquetFile(shard)
    info = json.loads(file.schema_arrow.metadata[b"huggingface"])["info"]
    names = info["features"]["license"]["names"]
    rows = file.read(columns=META_COLUMNS).to_pylist()
    for row in rows:
        row["license"] = names[row["license"]]
    return file, rows


def eligible(rows: list[dict], seed: int, pool: int) -> list[int]:
    """Row numbers: allowed license, url/title/artist present, one track per artist, random pool."""
    order = list(range(len(rows)))
    random.Random(seed).shuffle(order)
    seen, chosen = set(), []
    for i in order:
        r = rows[i]
        has_text = all(r[k].strip() for k in ("url", "title", "artist"))
        ok = r["license"] in ALLOWED_LICENSES and has_text
        if ok and r["artist"] not in seen:
            seen.add(r["artist"])
            chosen.append(i)
    return chosen[:pool]


def read_audio(file: pq.ParquetFile, wanted: list[int]) -> dict[int, dict]:
    sizes = [file.metadata.row_group(g).num_rows for g in range(file.num_row_groups)]
    offsets = np.cumsum([0, *sizes])
    out = {}
    for g in range(file.num_row_groups):
        rows = [r for r in wanted if offsets[g] <= r < offsets[g + 1]]
        if rows:
            column = file.read_row_group(g, columns=["audio"]).column("audio")
            out.update({r: column[int(r - offsets[g])].as_py() for r in rows})
    return out


def farthest_point(vectors: np.ndarray, count: int) -> list[int]:
    """Greedy maximin selection on centered vectors: each pick is the least similar to the picks."""
    mean = reference_mean(vectors)
    start = int(np.argmin(centered_scores(mean, vectors, np.zeros_like(mean))))  # least typical
    picked = [start]
    while len(picked) < count:
        nearest = np.max([centered_scores(vectors[p], vectors, mean) for p in picked], axis=0)
        nearest[picked] = np.inf
        picked.append(int(np.argmin(nearest)))
    return picked


def verify(url: str, title: str) -> bool:
    """FMA page reachable (HTTP 200) and it names the track. Any failure is just False."""
    try:
        request = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(request, timeout=20) as response:
            page = html.unescape(response.read(2_000_000).decode("utf-8", "replace")).casefold()
            return response.status == 200 and title.casefold() in page
    except Exception:  # noqa: BLE001 - offline, blocked, gone: not fatal
        return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--pool", type=int, default=150, help="candidates to embed")
    parser.add_argument("--references", type=int, default=30)
    parser.add_argument("--heldout", type=int, default=15)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--no-verify", action="store_true")
    args = parser.parse_args()

    name = f"data/train-{args.shard:05d}-of-00013.parquet"
    shard = Path(hf_hub_download(REPO, name, repo_type="dataset", revision=REPO_REVISION,
                                 local_dir=OUT / "_cache"))
    file, rows = read_metadata(shard)
    pool = eligible(rows, args.seed, args.pool)
    print(f"{len(rows)} rows in the shard, {len(pool)} candidates (license + url + one per artist)")

    audio = read_audio(file, pool)
    candidates, vectors = [], []
    for n, row in enumerate(pool, 1):
        try:
            vectors.append(embed_file(io.BytesIO(audio[row]["bytes"])))
            candidates.append((row, int(audio[row]["path"].split("_")[0])))
        except Exception as exc:  # noqa: BLE001 - undecodable or too short: skip the candidate
            print(f"  skip row {row}: {type(exc).__name__}: {exc}")
        if n % 25 == 0:
            print(f"  embedded {n}/{len(pool)}")
    matrix = np.stack(vectors)
    refs = farthest_point(matrix, args.references)
    rest = [i for i in range(len(candidates)) if i not in refs]
    mean = reference_mean(matrix[refs])
    similarity = np.max([centered_scores(matrix[r], matrix, mean) for r in refs], axis=0)
    held = sorted(rest, key=lambda i: -similarity[i])[: args.heldout]

    tracks = []
    for role, picks in (("reference", refs), ("heldout", held)):
        for i in picks:
            row, fma_id = candidates[i]
            meta = rows[row]
            ok = None if args.no_verify else verify(meta["url"], meta["title"])
            if not args.no_verify:
                time.sleep(1)
            tracks.append(AudioRef(
                id=f"fma-{fma_id:06d}", fma_id=fma_id, title=meta["title"].strip(),
                artist=meta["artist"].strip(), license=meta["license"], url=meta["url"].strip(),
                verified=bool(ok), verified_at=None if ok is None else date.today(), role=role,
            ))
    order = refs + held
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = AudioRefManifest(
        model_id=MODEL_ID, model_revision=MODEL_REVISION, created=date.today(), tracks=tracks,
        dataset={"repo": REPO, "revision": REPO_REVISION, "file": name},
    )
    (OUT / "manifest.json").write_text(manifest.model_dump_json(indent=1) + "\n", encoding="utf-8")
    vectors = matrix[order]
    # The centering mean covers exactly the references that can be matched (verified ones).
    centre = reference_mean(vectors[[i for i, _ in searchable(manifest)]])
    np.save(OUT / "embeddings.npy", vectors.astype(np.float32))
    np.save(OUT / "mean.npy", centre.astype(np.float32))

    refs_t = manifest.of_role("reference")
    print("licenses of the references:", dict(Counter(t.license for t in refs_t)))
    print("FMA pages verified:", sum(t.verified for t in tracks), "of", len(tracks),
          "(not verified: unreachable or title not found; the build does not fail)")
    print("held-out tracks:", len(manifest.of_role("heldout")), "- no genre column in this pack")


if __name__ == "__main__":
    main()
