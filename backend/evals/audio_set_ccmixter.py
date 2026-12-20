"""ccMixter -> remix / a cappella pairs with a known parent (plan classes 5 and 3-ish).

ccMixter's query API names, for every upload, the uploads it was made from (`sources=<id>`) and
the uploads made from it (`remixes=<id>`). Those links are the ground truth of the pairs: nobody
here judges whether a remix "is" its parent. Only CC BY and CC0 uploads are kept, for the parent
and the child (no NC, ND, SA), and both files must be an MP3 of a usable length and size. A pair
stays only if both artists land in the same partition (audio_set_schema.partition_of).

State on 16 December 2026: the API answers, but ccMixter answers **HTTP 403 to every file
download** of this client. That is a refusal and is not worked around (no other client name, no
referer); the build asks for 0 pairs by default. The code stays for the day the files can be
obtained (permission from ccMixter, or by hand into the cache directory).
"""

import base64
import hashlib
import re
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
from audio_set_schema import Audio, Relation, SetItem, partition_of
from mutagen.mp3 import MP3

API = "https://ccmixter.org/api/query"
HEADERS = {"User-Agent": "music-rights-agent-eval/0.1 (license-checked research set)"}
PAUSE_S = 0.5  # between requests
PAGE = 1  # one upload per request: larger pages often end in a 502 from the API
MIN_S, MAX_S, MAX_BYTES = 20.0, 600.0, 15 * 1024 * 1024
# CC BY (any version) and CC0; the license URL is what ccMixter stores per upload.
OK_LICENSE = re.compile(
    r"^https?://creativecommons\.org/(licenses/by/\d\.\d|publicdomain/zero/1\.0)/?$")


@dataclass
class Upload:
    upload_id: int
    title: str
    user: str  # ccMixter user name: the artist id
    user_name: str  # display name
    license_name: str
    license_url: str
    page_url: str
    download_url: str
    sha1: str  # base32, as ccMixter gives it
    bytes: int
    tags: str


def _size(text: str) -> int:
    match = re.search(r"([\d.]+)\s*(MB|KB|GB)", text or "")
    return int(float(match[1]) * {"KB": 1e3, "MB": 1e6, "GB": 1e9}[match[2]]) if match else 0


def parse(entry: dict) -> Upload | None:
    """An upload with an allowed license and an MP3 file, or None."""
    if not OK_LICENSE.match(entry.get("license_url", "")):
        return None
    mp3s = [f for f in entry.get("files", []) if f.get("file_nicname") == "mp3"
            and f.get("file_format_info", {}).get("media-type") == "audio"
            and str(f.get("download_url", "")).lower().endswith(".mp3")]
    if len(mp3s) != 1 or mp3s[0].get("file_is_remote"):  # stem packs have several: ambiguous
        return None
    mp3 = mp3s[0]
    size = _size(mp3.get("file_filesize", ""))
    if not 0 < size <= MAX_BYTES:
        return None
    return Upload(
        entry["upload_id"], str(entry["upload_name"]).strip(), entry["user_name"],
        entry.get("user_real_name") or entry["user_name"], entry["license_name"],
        entry["license_url"], entry["file_page_url"], mp3["download_url"],
        mp3.get("file_extra", {}).get("sha1", ""), size, entry.get("upload_tags", ""))


def query(client: httpx.Client, **params) -> list[dict]:
    """One API call. The server answers 502 now and then for a query it answered a second ago, so
    a failure is retried with a growing pause; anything but a list is an empty answer."""
    for attempt in range(3):
        time.sleep(PAUSE_S if attempt == 0 else 2.0**attempt)
        try:
            reply = client.get(API, params={"f": "json", **params}, timeout=60)
            if reply.status_code == 200:
                data = reply.json()
                return data if isinstance(data, list) else []
        except (httpx.HTTPError, ValueError):
            pass
    return []


def evidence(**params) -> str:
    return str(httpx.URL(API, params={"f": "json", **params}))


def find_pairs(client: httpx.Client, want_acappella: int, want_remix: int,
               seed: int) -> list[tuple[str, Upload, Upload, str]]:
    """(kind, parent, child, evidence URL); one pair per parent, one per child artist."""
    pairs: list[tuple[str, Upload, Upload, str]] = []
    used_parents: set[int] = set()
    used_artists: set[str] = set()

    def take(kind: str, parent: Upload, child: Upload, url: str) -> None:
        if parent.upload_id in used_parents or {parent.user, child.user} & used_artists:
            return
        if partition_of(f"ccm:{parent.user}", seed) != partition_of(f"ccm:{child.user}", seed):
            return
        pairs.append((kind, parent, child, url))
        used_parents.add(parent.upload_id)
        used_artists.update({parent.user, child.user})

    # a cappellas that were remixed: the vocals of the parent are inside the child
    offset = 0
    while sum(p[0] == "acappella" for p in pairs) < want_acappella and offset < 600:
        for entry in query(client, lic="by", tags="acappella", sort="rank", limit=PAGE,
                           offset=offset):
            parent = parse(entry)
            if parent is None:
                continue
            for child_entry in query(client, remixes=parent.upload_id, limit=PAGE):
                child = parse(child_entry)
                if child and child.upload_id != parent.upload_id:
                    take("acappella", parent, child, evidence(remixes=parent.upload_id))
                    break
        offset += PAGE
    # remixes in general: parent = the (first) source ccMixter names for the child
    offset = 0
    while sum(p[0] == "remix" for p in pairs) < want_remix and offset < 600:
        for entry in query(client, lic="by", tags="remix", sort="rank", limit=PAGE,
                           offset=offset):
            child = parse(entry)
            if child is None:
                continue
            for source_entry in query(client, sources=child.upload_id, limit=PAGE):
                parent = parse(source_entry)
                if parent and parent.upload_id != child.upload_id:
                    take("remix", parent, child, evidence(sources=child.upload_id))
                    break
        offset += PAGE
    return pairs


def download(client: httpx.Client, upload: Upload, cache: Path) -> Path | None:
    """Fetch the MP3 into the git-ignored cache and check it against ccMixter's own SHA-1."""
    target = cache / f"{upload.upload_id}.mp3"
    if not target.exists():
        time.sleep(PAUSE_S)
        try:
            reply = client.get(upload.download_url, timeout=120, follow_redirects=True)
        except httpx.HTTPError:
            return None
        if reply.status_code == 403:
            raise PermissionError("ccMixter refused the download (HTTP 403); not worked around")
        if reply.status_code != 200 or len(reply.content) > MAX_BYTES:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(reply.content)
    if upload.sha1:
        pad = "=" * (-len(upload.sha1) % 8)
        expected = base64.b32decode(upload.sha1 + pad).hex()
        if hashlib.sha1(target.read_bytes()).hexdigest() != expected:  # noqa: S324 - integrity
            target.unlink()
            return None
    return target


def to_item(upload: Upload, role: str, path: Path, base: Path, seed: int) -> SetItem | None:
    data = path.read_bytes()
    try:
        seconds = round(MP3(path).info.length, 2)
    except Exception:  # noqa: BLE001 - not a readable MP3: skip the item
        return None
    if not MIN_S <= seconds <= MAX_S:
        return None
    artist_id = f"ccm:{upload.user}"
    return SetItem(
        id=f"ccm-{upload.upload_id}", source="ccmixter", role=role,
        partition=partition_of(artist_id, seed), title=upload.title, artist=upload.user_name,
        artist_id=artist_id, license=upload.license_name, license_url=upload.license_url,
        page_url=upload.page_url,
        audio=Audio(kind="file", ref=str(path.relative_to(base)),
                    sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                    duration_s=seconds, format="MP3"),
        attribution=(f"“{upload.title}” by {upload.user_name}, {upload.license_name}, "
                     f"{upload.page_url}"),
    )


def relation(kind: str, parent: SetItem, child: SetItem, url: str) -> Relation:
    return Relation(kind="acappella_of" if kind == "acappella" else "remix_of",
                    child=child.id, parent=parent.id, evidence=url)
