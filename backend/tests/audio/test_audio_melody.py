"""Stage E: the melody line, its alignment and the index. Pure numpy; Basic Pitch only where
its package and model are installed."""

import numpy as np
import pytest

pytest.importorskip("soundfile")

from music_rights_agent.audio import melody  # noqa: E402
from music_rights_agent.audio.constants import MELODY_CLIP as CLIP  # noqa: E402
from music_rights_agent.audio.spread import spread  # noqa: E402


def naive(query: np.ndarray, reference: np.ndarray) -> float:
    """Smith-Waterman with a full matrix, the textbook way."""
    h = np.zeros((len(query) + 1, len(reference) + 1))
    for i in range(1, len(query) + 1):
        for j in range(1, len(reference) + 1):
            step = melody.MATCH if query[i - 1] == reference[j - 1] else melody.MISMATCH
            h[i, j] = max(0, h[i - 1, j - 1] + step, h[i - 1, j] - 1, h[i, j - 1] - 1)
    return h.max() / len(query)


def test_the_alignment_is_smith_waterman() -> None:
    rng = np.random.default_rng(1)
    for _ in range(40):
        q = rng.integers(-2, 3, rng.integers(3, 25)).astype(np.int8)
        r = rng.integers(-2, 3, rng.integers(3, 60)).astype(np.int8)
        assert melody.align(q, r) == pytest.approx(naive(q, r))


def test_a_stretch_of_a_row_finds_its_place_in_it() -> None:
    rng = np.random.default_rng(2)
    reference = rng.integers(-2, 3, 400).astype(np.int8)
    other = rng.integers(-2, 3, 400).astype(np.int8)
    query = reference[150:200]
    assert melody.align(query, reference) == pytest.approx(melody.MATCH)  # every step matches
    assert melody.align(query, other) < melody.MATCH / 2


def test_an_empty_row_scores_nothing() -> None:
    assert melody.align(np.zeros(0, np.int8), np.ones(5, np.int8)) == 0.0
    assert melody.align(np.ones(5, np.int8), np.zeros(0, np.int8)) == 0.0


def test_the_melody_line_is_the_top_note_of_each_onset_and_steps_are_clipped() -> None:
    found = [(0.00, 0.5, 60), (0.02, 0.5, 64), (0.50, 1.0, 67), (0.51, 1.0, 55),
             (1.00, 1.5, 59), (2.00, 2.5, 90)]
    # top notes 64, 67, 59, 90: steps +3, -8, +31, clipped to the limits
    assert melody.intervals(found).tolist() == [min(3, CLIP), max(-8, -CLIP), CLIP]


def test_the_steps_do_not_depend_on_the_key() -> None:
    found = [(0.0, 0.4, 60), (0.5, 0.9, 62), (1.0, 1.4, 59), (1.5, 1.9, 64)]
    higher = [(s, e, p + 5) for s, e, p in found]
    assert melody.intervals(found).tolist() == melody.intervals(higher).tolist()


def test_a_score_is_read_against_the_others() -> None:
    z = spread({"a": 1.0, "b": 1.1, "c": 0.9, "d": 5.0})
    assert z["d"] > 5 and abs(z["a"]) < 1 and z["c"] < 0
    assert all(v == 0 for v in spread({"a": 2.0, "b": 2.0}).values())  # no spread, no signal


def make_index() -> melody.MelodyIndex:
    rng = np.random.default_rng(3)
    index = melody.MelodyIndex()
    for name in ("one", "two", "three", "four", "five"):
        index.add(name, rng.integers(-2, 3, 300).astype(np.int8))
    return index


def test_the_index_finds_the_row_a_query_was_cut_from() -> None:
    index = make_index()
    top = index.search(index.rows[2][100:160], top=2)
    assert top[0].reference_id == "three" and top[0].z > top[1].z


def test_the_index_survives_saving_without_a_pickle(tmp_path) -> None:
    index = make_index()
    index.save(tmp_path)
    loaded = melody.MelodyIndex.load(tmp_path)
    assert loaded.names == index.names
    assert all(np.array_equal(a, b) for a, b in zip(loaded.rows, index.rows, strict=True))
    (tmp_path / "melody.json").write_text('{"names": ["only-one"]}', encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        melody.MelodyIndex.load(tmp_path)


def test_an_empty_index_finds_nothing() -> None:
    assert melody.MelodyIndex().search(np.ones(5, np.int8)) == []


def test_basic_pitch_hears_a_played_row_of_notes() -> None:
    pytest.importorskip("onnxruntime")
    pytest.importorskip("basic_pitch")
    pytest.importorskip("scipy")
    rate, pitches = 16_000, [60, 64, 67, 72]
    t = np.arange(int(0.6 * rate)) / rate
    wave = np.concatenate([
        0.5 * np.sin(2 * np.pi * 440 * 2 ** ((p - 69) / 12) * t) * np.minimum(1, t * 50)
        for p in pitches
    ]).astype(np.float32)

    heard = melody.notes(wave, rate)

    assert [p for _, _, p in heard] == pitches
    assert melody.intervals(heard).tolist() == [min(4, CLIP), min(3, CLIP), min(5, CLIP)]
