"""Stage D: chroma, the cover alignment and the index, on chords played as plain tones.
Needs essentia (extra audio-cover) and scipy; no model, no network."""

import numpy as np
import pytest

pytest.importorskip("essentia")
pytest.importorskip("scipy")
pytest.importorskip("soundfile")

from music_rights_agent.audio import constants, cover  # noqa: E402

RATE = constants.COVER_RATE


def chords(roots: list[int], seconds_each: float = 2.0, semitones: int = 0) -> np.ndarray:
    """Major triads on the given roots (MIDI numbers), each held for `seconds_each`."""
    t = np.arange(int(seconds_each * RATE)) / RATE
    out = []
    for root in roots:
        tone = sum(np.sin(2 * np.pi * 440 * 2 ** ((root + step + semitones - 69) / 12) * t)
                   for step in (0, 4, 7))
        out.append(tone / 3 * np.minimum(1, t * 40))
    return np.concatenate(out).astype(np.float32)


def progression(seed: int, length: int = 20) -> list[int]:
    rng = np.random.default_rng(seed)
    return [int(x) for x in rng.integers(48, 60, length)]


def test_a_tone_lands_in_its_pitch_class() -> None:
    t = np.arange(4 * RATE) / RATE
    a4 = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    c4 = np.sin(2 * np.pi * 261.63 * t).astype(np.float32)

    assert cover.chroma(a4, RATE).mean(axis=0).argmax() == 0  # HPCP starts at the reference A
    assert cover.chroma(c4, RATE).mean(axis=0).argmax() == 3  # C is 3 semitones above A


def test_chroma_is_pooled_and_cut_to_the_requested_seconds() -> None:
    wave = chords(progression(0, 10), 2.0)  # 20 s
    frames = cover.chroma(wave, RATE)
    hop_s = constants.COVER_HOP * constants.COVER_POOL / RATE

    assert frames.shape[1] == 12 and frames.dtype == np.float32
    assert len(frames) == pytest.approx(20 / hop_s, abs=2)
    assert len(cover.chroma(wave, RATE, seconds=10)) == pytest.approx(10 / hop_s, abs=2)
    assert len(cover.chroma(np.repeat(wave, 3), 3 * RATE)) == len(frames)  # another rate


def test_a_stretch_of_a_song_in_another_key_scores_higher_than_another_song() -> None:
    song = progression(1, 40)  # 80 s
    reference = cover.chroma(chords(song), RATE)
    stretch = cover.chroma(chords(song[10:25], semitones=3), RATE)  # 30 s, 3 semitones up
    other = cover.chroma(chords(progression(2, 40)), RATE)

    assert cover.similarity(stretch, reference) > 1.5 * cover.similarity(stretch, other)


def test_too_short_to_stack_scores_nothing() -> None:
    short = np.ones((constants.COVER_STACK, 12), np.float32)
    assert cover.similarity(short, short) == 0.0


def make_index() -> cover.CoverIndex:
    index = cover.CoverIndex()
    for seed in range(4):
        index.add(f"song-{seed}", cover.chroma(chords(progression(10 + seed, 30)), RATE))
    return index


def test_the_index_finds_the_song_a_stretch_was_cut_from() -> None:
    index = make_index()
    query = cover.chroma(chords(progression(12, 30)[5:20], semitones=-2), RATE)

    top = index.search(query, top=2)

    assert top[0].reference_id == "song-2" and top[0].z > top[1].z


def test_the_index_survives_saving_without_a_pickle(tmp_path) -> None:
    index = make_index()
    index.save(tmp_path)
    loaded = cover.CoverIndex.load(tmp_path)
    assert loaded.names == index.names
    assert all(np.array_equal(a, b) for a, b in zip(loaded.rows, index.rows, strict=True))
    (tmp_path / "cover.json").write_text('{"names": ["only-one"]}', encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        cover.CoverIndex.load(tmp_path)


def test_an_empty_index_finds_nothing() -> None:
    assert cover.CoverIndex().search(np.ones((50, 12), np.float32)) == []
