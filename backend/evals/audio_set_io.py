"""Read the audio of eval-set items as mono float32 at 16 kHz, and store synthetic audio as FLAC.

FMA audio lives in the pack's parquet shards (git-ignored, data/audio_refs/_cache); the other
sources are files under data/audio_eval/_cache. Only the bytes of the items that are asked for
are held in memory, and an item is decoded when it is used, never cached decoded (the pack has
tracks of ten minutes and this runs on an 8 GB machine).
"""

import hashlib
import io
from pathlib import Path

import numpy as np
import soundfile as sf
from audio_set_schema import Audio, Manifest
from audio_set_transforms import RATE, resample, to_flac

HERE = Path(__file__).parent
OUT = HERE.parent / "data/audio_eval"
SHARDS = HERE.parent / "data/audio_refs/_cache/data"


def fma_bytes(manifest: Manifest, wanted: set[str], shards: Path = SHARDS) -> dict[str, bytes]:
    """The raw bytes of the wanted pack items, read shard by shard, row group by row group."""
    import pyarrow.parquet as pq

    by_shard: dict[str, dict[str, str]] = {}
    for item in manifest.items:
        if item.id in wanted and item.audio.kind == "fma_shard":
            shard, row = item.audio.ref.split("#")
            by_shard.setdefault(shard, {})[row] = item.id
    found: dict[str, bytes] = {}
    for shard, rows in by_shard.items():
        file = pq.ParquetFile(shards / shard)
        for group in range(file.num_row_groups):
            for cell in file.read_row_group(group, columns=["audio"]).column("audio").to_pylist():
                if cell["path"] in rows:
                    found[rows[cell["path"]]] = cell["bytes"]
    return found


class Reader:
    """`wave(item_id)`: the item's audio, mono, 16 kHz, float32."""

    def __init__(self, manifest: Manifest, wanted: set[str], root: Path = OUT) -> None:
        self.items = manifest.by_id()
        self.root = root
        self.pack = fma_bytes(manifest, wanted)

    def wave(self, item_id: str) -> np.ndarray:
        item = self.items[item_id]
        raw = self.pack[item_id] if item.audio.kind == "fma_shard" \
            else (self.root / item.audio.ref).read_bytes()
        data, rate = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
        return resample(data.mean(axis=1), rate, RATE)


def store_flac(wave: np.ndarray, rel_path: str, root: Path = OUT) -> Audio:
    """Write `wave` (16 kHz mono) losslessly under `root` and describe it for the manifest."""
    data = to_flac(wave, RATE)
    path = root / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return Audio(kind="file", ref=rel_path, sha256=hashlib.sha256(data).hexdigest(),
                 bytes=len(data), duration_s=round(len(wave) / RATE, 2), format="FLAC")
