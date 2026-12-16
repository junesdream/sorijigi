"""Stage B: landmark fingerprints. Synthetic "songs" (random notes with harmonics), no model, no
network. The numbers of the real evaluation are in docs/evaluation/audio_landmark_spike.md."""

import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

pytest.importorskip("scipy")

from music_rights_agent.audio import constants  # noqa: E402
from music_rights_agent.audio.landmark import LandmarkIndex, to_landmark_rate  # noqa: E402
from music_rights_agent.schemas.audio import LandmarkMatch  # noqa: E402

RATE = 16_000


def song(seed: int, seconds: int = 40) -> np.ndarray:
    """Two random notes every quarter second, three harmonics, a little noise."""
    rng = np.random.default_rng(seed)
    out = np.zeros(seconds * RATE)
    t = np.arange(RATE // 4) / RATE
    for step in range(seconds * 4):
        for _voice in range(2):
            freq = 220 * 2 ** (rng.integers(0, 24) / 12)
            harmonics = ((1, 1), (2, 0.5), (3, 0.3))
            tone = sum(a * np.sin(2 * np.pi * freq * h * t) for h, a in harmonics)
            out[step * len(t): (step + 1) * len(t)] += 0.2 * tone * np.exp(-4 * t)
    return (out + 0.01 * rng.normal(size=len(out))).astype(np.float32)


@pytest.fixture(scope="module")
def songs() -> dict[str, np.ndarray]:
    return {"a": song(1), "b": song(2), "c": song(3)}


@pytest.fixture(scope="module")
def index(songs) -> LandmarkIndex:
    built = LandmarkIndex(hashbits=16)  # 2^16 buckets: plenty for two songs, quick to allocate
    for name in ("a", "b"):
        assert built.add(name, songs[name], RATE) > 500
    return built


def test_the_whole_song_matches_itself_at_offset_zero(index, songs) -> None:
    top = index.query(songs["a"], RATE)[0]
    assert top.reference_id == "a" and top.offset_s == 0.0 and top.score > 1000
    assert top.query_hashes > 1000 and top.query_end_s > 30


def test_an_excerpt_is_placed_in_the_reference(index, songs) -> None:
    top = index.query(songs["a"][15 * RATE: 25 * RATE], RATE)[0]
    assert top.reference_id == "a" and top.score > 200
    assert top.offset_s == pytest.approx(15.0, abs=0.1)  # reference time minus query time
    assert 14 < top.reference_start_s < 17 and 23 < top.reference_end_s < 26
    assert 0 <= top.query_start_s < 3 and 7 < top.query_end_s <= 10


def test_noise_and_a_quieter_copy_still_match(index, songs) -> None:
    noisy = songs["a"] + 0.05 * np.random.default_rng(0).normal(size=len(songs["a"]))
    assert index.query(noisy.astype(np.float32), RATE)[0].reference_id == "a"
    quiet = 0.5 * songs["a"][5 * RATE: 13 * RATE]
    top = index.query(quiet, RATE)[0]
    assert top.reference_id == "a" and top.offset_s == pytest.approx(5.0, abs=0.1)


def test_another_sample_rate_gives_the_same_answer(index, songs) -> None:
    from scipy.signal import resample_poly

    high = resample_poly(songs["a"][15 * RATE: 25 * RATE], 441, 160).astype(np.float32)
    top = index.query(high, 44_100)[0]
    assert top.reference_id == "a" and top.offset_s == pytest.approx(15.0, abs=0.1)


def test_an_unrelated_song_scores_far_below_a_match(index, songs) -> None:
    match = index.query(songs["a"][10 * RATE: 30 * RATE], RATE)[0].score
    other = index.query(songs["c"][10 * RATE: 30 * RATE], RATE)
    assert match > 10 * max([m.score for m in other] + [1])


def test_a_speed_change_is_not_matched_that_is_the_known_limit(index, songs) -> None:
    from scipy.signal import resample_poly

    faster = resample_poly(songs["a"], 20, 21).astype(np.float32)  # +5 % speed and pitch
    full = index.query(songs["a"], RATE)[0].score
    best = max([m.score for m in index.query(faster, RATE)] + [0])
    assert best < 0.05 * full


def test_nothing_comes_back_for_silence_short_audio_or_an_empty_index(index, songs) -> None:
    assert index.query(np.zeros(10 * RATE, np.float32), RATE) == []
    assert index.query(songs["a"][:RATE], RATE) == []  # 1 s: below LANDMARK_MIN_AUDIO_S
    assert LandmarkIndex(hashbits=8).query(songs["a"], RATE) == []


def test_each_reference_appears_once_best_first(index, songs) -> None:
    both = songs["a"][:20 * RATE] + songs["b"][:20 * RATE]  # two references in one query
    hits = index.query(both, RATE, top=5)
    assert [h.reference_id for h in hits].count("a") == 1
    assert {h.reference_id for h in hits} == {"a", "b"}
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_a_name_can_be_added_once_and_too_long_audio_is_refused(songs) -> None:
    small = LandmarkIndex(hashbits=8, maxtime=2**8)  # 2^8 frames: about 5.9 s
    with pytest.raises(ValueError, match="longer than the index"):
        small.add("long", songs["a"], RATE)
    full = LandmarkIndex(hashbits=8)
    full.add("a", songs["a"][:10 * RATE], RATE)
    with pytest.raises(ValueError, match="already in the index"):
        full.add("a", songs["a"][:10 * RATE], RATE)


def test_the_saved_index_answers_the_same_and_holds_no_pickle(index, songs, tmp_path: Path) -> None:
    index.save(tmp_path)
    loaded = LandmarkIndex.load(tmp_path)
    query = songs["a"][15 * RATE: 25 * RATE]
    assert loaded.names == ["a", "b"]
    assert loaded.query(query, RATE) == index.query(query, RATE)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "counts.npy", "hashesperid.npy", "index.json", "table.npy"]
    meta = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    meta["audfprint_commit"] = "0" * 40
    (tmp_path / "index.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="another version"):
        LandmarkIndex.load(tmp_path)


def test_resampling_keeps_the_length_and_the_dtype() -> None:
    wave = np.zeros(RATE, np.float32)
    out = to_landmark_rate(wave, RATE)
    assert out.dtype == np.float32 and len(out) == pytest.approx(constants.LANDMARK_RATE, abs=2)
    same = np.zeros(constants.LANDMARK_RATE, np.float32)
    assert len(to_landmark_rate(same, constants.LANDMARK_RATE)) == len(same)


def test_the_vendored_copy_names_the_commit_the_code_uses() -> None:
    readme = Path(constants.__file__).parent / "vendor/audfprint/README.md"
    assert constants.VENDORED_AUDFPRINT_COMMIT in readme.read_text(encoding="utf-8")


def test_a_match_cannot_end_before_it_starts() -> None:
    kwargs = dict(reference_id="a", score=10, query_hashes=100, offset_s=1.0,
                  reference_start_s=2.0, reference_end_s=3.0)
    assert LandmarkMatch(query_start_s=1.0, query_end_s=2.0, **kwargs).score == 10
    with pytest.raises(ValidationError, match="query_end_s"):
        LandmarkMatch(query_start_s=2.0, query_end_s=1.0, **kwargs)


def test_stats_count_tracks_and_hashes_and_report_what_a_full_bucket_drops():
    index = LandmarkIndex(hashbits=8, depth=1)  # 256 slots for thousands of hashes: overflows
    added = sum(index.add(f"s{i}", song(i, seconds=20), RATE) for i in range(3))
    stats = index.stats()
    assert stats["tracks"] == 3
    assert stats["hashes"] == added
    assert 0 < stats["dropped_share"] < 1
    assert 0 < stats["full_buckets_share"] <= 1
    roomy = LandmarkIndex()
    roomy.add("a", song(1, seconds=20), RATE)
    assert roomy.stats()["dropped_share"] == 0
    assert roomy.stats()["table_mb"] == 400  # 2**20 buckets * 100 slots * 4 bytes
