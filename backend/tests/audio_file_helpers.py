"""Tiny valid WAV, MP3 and FLAC files built by hand (no soundfile, no encoder: runs in CI)."""

import io
import struct
import wave

from mutagen.id3 import ID3, TALB, TIT2, TPE1
from mutagen.wave import WAVE

MP3_FRAME = bytes([0xFF, 0xFB, 0x90, 0x64]) + b"\x00" * 413  # MPEG-1 layer 3, 128 kbps, 44.1 kHz


def _id3(**texts: str) -> ID3:
    frames = {"title": TIT2, "artist": TPE1, "album": TALB}
    tag = ID3()
    for name, text in texts.items():
        tag.add(frames[name](encoding=3, text=text))
    return tag


def make_wav(seconds: int = 2, rate: int = 8000, **tags: str) -> bytes:
    """Silent 16-bit mono WAV; `title`, `artist` and `album` become ID3 tags in the file."""
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(b"\x00\x00" * rate * seconds)
    if tags:
        audio = WAVE(out)
        audio.add_tags()
        for frame in _id3(**tags).values():
            audio.tags.add(frame)
        audio.save(out)
    return out.getvalue()


def make_mp3(frames: int = 40, **tags: str) -> bytes:
    """MP3 of `frames` silent frames (about 26 ms each) with optional ID3 tags in front."""
    out = io.BytesIO(MP3_FRAME * frames)
    if tags:
        _id3(**tags).save(out)
    return out.getvalue()


def make_flac(seconds: int = 2, rate: int = 44100, **tags: str) -> bytes:
    """FLAC with a STREAMINFO block (and Vorbis comments for the tags); no audio frames."""
    streaminfo = struct.pack(">HH", 4096, 4096) + bytes(6)  # block and frame sizes (unknown)
    streaminfo += ((rate << 44) | (15 << 36) | rate * seconds).to_bytes(8, "big") + bytes(16)
    blocks = [(0, streaminfo)]
    if tags:
        comments = [f"{name.upper()}={text}".encode() for name, text in tags.items()]
        body = struct.pack("<I", 1) + b"t" + struct.pack("<I", len(comments))
        body += b"".join(struct.pack("<I", len(c)) + c for c in comments)
        blocks.append((4, body))
    out = b"fLaC"
    for number, (kind, body) in enumerate(blocks, start=1):
        last = 0x80 if number == len(blocks) else 0
        out += bytes([last | kind]) + len(body).to_bytes(3, "big") + body
    return out + bytes(10)
