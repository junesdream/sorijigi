"""FMA commercial pack -> eval set items (references, distractors, negatives).

Reads the pack's shards (Hugging Face, pinned revision, git-ignored cache) and joins each track
with FMA's own metadata (fma_metadata.zip, CC BY 4.0): artist id, album id, top genre and the
license text, which is also a cross-check of the pack's license label. Only the license labels of
audio_set_schema / ALLOWED_LICENSES are used (no NC, ND, SA). Audio is read one row group at a
time, only to hash it and to read its length; nothing is decoded and nothing is copied.
"""

import csv
import hashlib
import io
import json
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import pyarrow.parquet as pq
from audio_set_schema import Audio, SetItem, partition_of, role_bucket
from mutagen.mp3 import MP3

from music_rights_agent.schemas.audio import ALLOWED_LICENSES

# Same pack and pinned commit as scripts/build_audio_refs.py (kept in one place there).
PACK_REPO = "benjamin-paine/free-music-archive-commercial-16khz-full"
PACK_REVISION = "4fad7a587e80adca671184bd017d1d6ae8ea9a1d"
SHARD_NAME = "train-{:05d}-of-00013.parquet"
MIN_S, MAX_S, MAX_BYTES = 60.0, 600.0, 15 * 1024 * 1024  # references must survive an excerpt
# The pack is clustered by artist (158 artists in 1,656 tracks of three shards), so artists, not
# tracks, are the scarce thing: an artist keeps several tracks, and the statistics later are
# bootstrapped over artists (audio_set_bars.py). role_bucket ranges; the rest are distractors.
REFERENCE_BELOW, NEGATIVE_BELOW = 25, 70
PER_ARTIST = {"reference": 6, "query": 10, "distractor": 100}
SAME_ARTIST_PER_ARTIST = 4
LICENSE_URLS = {  # the pack's own table (dataset card)
    "CC0 1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "Public Domain Mark 1.0": "https://creativecommons.org/publicdomain/mark/1.0/",
    **{f"CC-BY {v}": f"https://creativecommons.org/licenses/by/{v}/" for v in
       ("1.0", "2.0", "2.5", "3.0", "4.0")},
}


@dataclass
class Candidate:
    fma_id: int
    row: int
    shard: str
    path: str  # audio.path inside the shard
    title: str
    artist: str
    artist_id: int
    album_id: int
    genre: str
    license: str
    url: str
    seconds: float  # duration according to FMA's metadata


def label_agrees(pack_label: str, fma_text: str) -> bool:
    """Does FMA's license text for the track say the same as the pack's label?"""
    text = fma_text.casefold()
    restricted = any(w in text for w in ("noncommercial", "sharealike", "noderiv"))
    if pack_label.startswith("CC-BY"):
        return "attribution" in text and not restricted
    if pack_label.startswith("CC0"):
        return "cc0" in text or "zero" in text or "public domain" in text
    return "public domain" in text


def top_level_genres(zip_path: Path) -> dict[str, str]:
    """genre id -> title of its top-level genre (genres.csv of the FMA metadata)."""
    with zipfile.ZipFile(zip_path) as z, z.open("fma_metadata/genres.csv") as raw:
        rows = list(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8")))
    title = {r["genre_id"]: r["title"] for r in rows}
    return {r["genre_id"]: title[r["top_level"]] for r in rows if r["top_level"] in title}


def main_genre(genre_top: str, genres_all: str, top: dict[str, str]) -> str:
    """FMA's `genre_top` is empty for over half of the tracks that do have genre tags; then the
    most common top-level genre among the tags (ties: the one tagged first) is used instead."""
    if genre_top.strip():
        return genre_top.strip()
    ids = [x.strip() for x in genres_all.strip("[]").split(",") if x.strip()]
    votes = Counter(top[i] for i in ids if i in top)
    best = max(votes.values(), default=0)
    first = {top[i]: n for n, i in reversed(list(enumerate(ids))) if i in top}
    return min((g for g, n in votes.items() if n == best), key=lambda g: first[g], default="")


def read_fma_metadata(zip_path: Path, ids: set[int]) -> dict[int, dict]:
    """tracks.csv has a three-row header; keep only the wanted tracks and the columns we use."""
    wanted = {"genre_top": ("track", "genre_top"), "seconds": ("track", "duration"),
              "album_id": ("album", "id"), "artist_id": ("artist", "id"),
              "license": ("track", "license"), "genres_all": ("track", "genres_all")}
    top = top_level_genres(zip_path)
    out: dict[int, dict] = {}
    with zipfile.ZipFile(zip_path) as z, z.open("fma_metadata/tracks.csv") as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8"))
        head_a, head_b, _ = next(reader), next(reader), next(reader)
        group = ""
        names = []
        for a, b in zip(head_a, head_b, strict=True):
            group = a or group
            names.append((group, b))
        index = {key: names.index(pair) for key, pair in wanted.items()}
        for row in reader:
            if int(row[0]) in ids:
                found = {k: row[i] for k, i in index.items()}
                found["genre"] = main_genre(found["genre_top"], found["genres_all"], top)
                out[int(row[0])] = found
    return out


def read_pack(shard: Path) -> list[dict]:
    """Metadata of every row of a shard (no audio bytes), with the row number."""
    file = pq.ParquetFile(shard)
    names = json.loads(file.schema_arrow.metadata[b"huggingface"])["info"]["features"][
        "license"]["names"]
    table = file.read(columns=["audio.path", "title", "url", "artist", "license"])
    rows = table.to_pylist()
    for n, row in enumerate(rows):
        row["license"] = names[row["license"]]
        row["row"] = n
        row["path"] = row.pop("audio")["path"]
    return rows


def candidates(shards: list[Path], metadata_zip: Path) -> tuple[list[Candidate], dict]:
    """Eligible tracks of the shards, plus counts for the report (what was dropped and why)."""
    rows: list[tuple[Path, dict]] = [(s, r) for s in shards for r in read_pack(s)]
    meta = read_fma_metadata(metadata_zip, {int(r["path"].split("_")[0]) for _, r in rows})
    stats = defaultdict(int)
    stats["rows"] = len(rows)
    out = []
    for shard, r in rows:
        fma_id = int(r["path"].split("_")[0])
        m = meta.get(fma_id)
        if r["license"] not in ALLOWED_LICENSES:
            stats["license not allowed"] += 1
        elif not all(str(r[k]).strip() for k in ("url", "title", "artist")):
            stats["no title, artist or url"] += 1
        elif m is None or not m["artist_id"]:
            stats["not in fma_metadata"] += 1
        elif not label_agrees(r["license"], m["license"]):
            stats["license label differs from FMA metadata"] += 1
        elif m["genre"] == "Spoken":
            stats["spoken word, not music"] += 1
        elif not MIN_S <= float(m["seconds"] or 0) <= MAX_S:
            stats["length outside 60-600 s"] += 1
        else:
            out.append(Candidate(
                fma_id, r["row"], shard.name, r["path"], r["title"].strip(), r["artist"].strip(),
                int(m["artist_id"]), int(m["album_id"] or 0), m["genre"],
                r["license"], r["url"].strip(), float(m["seconds"])))
    stats["eligible"] = len(out)
    return out, dict(stats)


def _order(c: Candidate, seed: int) -> str:
    return hashlib.sha256(f"{seed}:order:{c.fma_id}".encode()).hexdigest()


def assign(cands: list[Candidate], seed: int) -> list[tuple[Candidate, str]]:
    """(candidate, role): an artist has one role, tracks are capped per artist.

    A reference artist's track from another album also becomes a query: it is the "same artist,
    other album" negative (audio_set_cases finds it again by its artist).
    """
    by_artist: dict[int, list[Candidate]] = defaultdict(list)
    for c in sorted(cands, key=lambda c: _order(c, seed)):
        by_artist[c.artist_id].append(c)
    picked = []
    for artist_id, tracks in by_artist.items():
        bucket = role_bucket(f"fma:{artist_id}", seed)
        role = ("reference" if bucket < REFERENCE_BELOW
                else "query" if bucket < NEGATIVE_BELOW else "distractor")
        chosen = tracks[: PER_ARTIST[role]]
        picked += [(c, role) for c in chosen]
        if role == "reference":
            albums = {c.album_id for c in chosen}
            other = [c for c in tracks[len(chosen):] if c.album_id not in albums]
            picked += [(c, "query") for c in other[:SAME_ARTIST_PER_ARTIST]]
    return picked


def audio_facts(shard: Path, wanted: dict[str, int]) -> dict[str, Audio]:
    """sha256, size and length of the wanted rows ({audio.path: row}); one row group at a time."""
    file = pq.ParquetFile(shard)
    sizes = [file.metadata.row_group(g).num_rows for g in range(file.num_row_groups)]
    starts = [sum(sizes[:g]) for g in range(len(sizes))]
    out: dict[str, Audio] = {}
    for g, start in enumerate(starts):
        rows = {p: r for p, r in wanted.items() if start <= r < start + sizes[g]}
        if not rows:
            continue
        column = file.read_row_group(g, columns=["audio"]).column("audio")
        for path, row in rows.items():
            cell = column[row - start].as_py()
            data = cell["bytes"]
            try:
                seconds = round(MP3(io.BytesIO(data)).info.length, 2)
            except Exception:  # noqa: BLE001 - header unreadable: the item is dropped by the caller
                seconds = None
            out[path] = Audio(kind="fma_shard", ref=f"{shard.name}#{path}",
                              sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                              duration_s=seconds, format="MP3")
    return out


def to_item(c: Candidate, role: str, audio: Audio, seed: int) -> SetItem:
    artist_id = f"fma:{c.artist_id}"
    return SetItem(
        id=f"fma-{c.fma_id:06d}", source="fma", role=role, partition=partition_of(artist_id, seed),
        title=c.title, artist=c.artist, artist_id=artist_id,
        album_id=f"fma:{c.album_id}" if c.album_id else None, genre=c.genre or None,
        license=c.license, license_url=LICENSE_URLS[c.license], page_url=c.url, audio=audio,
        attribution=f"“{c.title}” by {c.artist}, {c.license}, {c.url}",
    )
