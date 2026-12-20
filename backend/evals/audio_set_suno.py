"""CC BY Suno tracks -> the AI side of the detector (stage F) eval set.

Source: the Hugging Face dataset robertbschuette/suno-ai-music-dataset (CC BY 4.0, tracks made by
the dataset's author on a Suno Pro plan; so the rights holder of the audio is the one who licensed
it). Its index lists several generator versions, which is what the detector must be judged on
(older versions are what it was trained on, newer ones are the test). The README names only V5.5;
the index has v2 to v5.5: the index is what is used, and the difference is written in `sources`.

Not used on purpose: SONICS (dataset CC BY-NC 4.0, research only) and blanchon/udio_dataset (its
CC0 label covers the compilation only; the dataset card says the audio rights are not cleared).
Tracks are checked against the LFS hash of the repository before they are used.
"""

import csv
import hashlib
import io
import time
from pathlib import Path

import httpx
from audio_set_schema import Audio, SetItem, partition_of
from mutagen.mp3 import MP3

REPO = "robertbschuette/suno-ai-music-dataset"
REVISION = "8420cf513c3f13f7def4a1d33fa0390b6422ad7a"
HOST = "https://huggingface.co"
PAGE = f"{HOST}/datasets/{REPO}"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
CREATOR = "Kukito"  # the author named in the dataset card (HF user robertbschuette)
# Tracks per generator version: the two common ones sampled, the rare older ones all kept.
PER_VERSION = {"v5.5": 50, "v5": 50, "v4.5-all": 10, "v4": 10, "v3.5": 10, "v2": 2}
MIN_S, MAX_S, MAX_BYTES = 30.0, 600.0, 15 * 1024 * 1024


def _get(client: httpx.Client, url: str, **kw) -> httpx.Response:
    for attempt in range(4):
        time.sleep(0.3 * attempt)
        try:
            reply = client.get(url, timeout=120, follow_redirects=True, **kw)
            if reply.status_code == 200:
                return reply
        except httpx.HTTPError:
            pass
    raise RuntimeError(f"could not fetch {url}")


def index(client: httpx.Client) -> tuple[list[dict], dict[str, str]]:
    """The dataset's rows and {file path: LFS sha256} from the repository tree."""
    text = _get(client, f"{PAGE}/resolve/{REVISION}/metadata.csv").content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    tree = _get(client, f"{HOST}/api/datasets/{REPO}/tree/{REVISION}",
                params={"recursive": "true"}).json()
    hashes = {t["path"]: t["lfs"]["oid"] for t in tree if t.get("lfs")}
    return rows, hashes


def pick(rows: list[dict], seed: int) -> list[dict]:
    """A deterministic sample per generator version (hash order), complete tracks only."""
    chosen = []
    for version, count in PER_VERSION.items():
        pool = [r for r in rows if r["major_model_version"] == version and r["status"] == "complete"
                and MIN_S <= float(r["duration"] or 0) <= MAX_S]
        pool.sort(key=lambda r: hashlib.sha256(f"{seed}:{r['id']}".encode()).hexdigest())
        chosen += pool[:count]
    return chosen


def download(client: httpx.Client, row: dict, lfs_sha: str, cache: Path) -> Path | None:
    target = cache / f"{row['id']}.mp3"
    if not target.exists():
        data = _get(client, f"{PAGE}/resolve/{REVISION}/{row['file_name']}").content
        if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != lfs_sha:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return target


def to_item(row: dict, path: Path, base: Path, seed: int) -> SetItem | None:
    data = path.read_bytes()
    try:
        seconds = round(MP3(path).info.length, 2)
    except Exception:  # noqa: BLE001 - unreadable: skip the item
        return None
    title = (row["title"] or row["id"]).strip()
    tool = f"Suno {row['major_model_version']} ({row['model_name']})"
    return SetItem(
        id=f"suno-{row['id'][:8]}", source="suno_cc", role="query",
        partition=partition_of(f"suno:{row['id']}", seed), title=title, artist=CREATOR,
        artist_id="suno:creator", license="CC-BY 4.0", license_url=LICENSE_URL, page_url=PAGE,
        is_ai=True, ai_tool=tool,
        audio=Audio(kind="file", ref=str(path.relative_to(base)),
                    sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                    duration_s=seconds, format="MP3"),
        attribution=f"“{title}”, {CREATOR}, made with {tool}, CC-BY 4.0, {PAGE}",
    )
