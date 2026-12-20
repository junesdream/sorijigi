"""The transforms and the SYNTHETIC items of the audio eval set: made from noise, no model, no
network. The ground truth (which seconds of the parent are where) is checked against the audio."""

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from pydantic import ValidationError

pytest.importorskip("soundfile")
pytest.importorskip("scipy")
sys.path.insert(0, str(Path(__file__).parents[2] / "evals"))

import audio_set_cases as cases  # noqa: E402
import audio_set_render as render  # noqa: E402
import audio_set_schema as schema  # noqa: E402
import audio_set_synthetic as syn  # noqa: E402
import audio_set_transforms as tr  # noqa: E402
from audio_set_schema import Audio, Manifest, SetItem, Synthetic  # noqa: E402

RATE = tr.RATE


def noise(seconds: float, seed: int) -> np.ndarray:
    return (0.1 * np.random.default_rng(seed).normal(size=int(seconds * RATE))).astype(np.float32)


def at(wave: np.ndarray, start: float, length: float) -> np.ndarray:
    return wave[round(start * RATE): round((start + length) * RATE)]


def same(a: np.ndarray, b: np.ndarray) -> bool:
    n = min(len(a), len(b))
    return n > 0 and float(np.corrcoef(a[:n], b[:n])[0, 1]) > 0.999


def parent(item_id: str, artist: str = "fma:1", genre: str = "Rock", **kw) -> SetItem:
    base = dict(
        id=item_id, source="fma", role="reference", partition=schema.partition_of(artist),
        title="Song", artist="A", artist_id=artist, genre=genre, license="CC-BY 4.0",
        license_url="u", page_url="p", attribution="Song by A, CC-BY 4.0",
        audio=Audio(kind="file", ref="x.mp3", sha256="0" * 64, bytes=1, duration_s=100.0,
                    format="MP3"))
    return SetItem(**(base | kw))


def test_transforms_are_deterministic_and_unknown_names_fail() -> None:
    wave = noise(40, 1)
    first = tr.apply("excerpt10", wave, RATE, np.random.default_rng(3))
    second = tr.apply("excerpt10", wave, RATE, np.random.default_rng(3))
    assert np.array_equal(first.wave, second.wave) and first.spans == second.spans
    with pytest.raises(KeyError):
        tr.apply("not_a_transform", wave, RATE, np.random.default_rng(0))


def test_an_excerpt_says_where_it_came_from() -> None:
    wave = noise(60, 2)
    out = tr.apply("excerpt10", wave, RATE, np.random.default_rng(5))
    span = out.spans[0]
    assert len(out.wave) == 10 * RATE and span.parent_start_s > 0
    assert same(out.wave, at(wave, span.parent_start_s, 10))


def test_a_splice_puts_the_reference_into_the_host_where_it_says() -> None:
    ref, host = noise(60, 3), noise(90, 4)
    out = tr.apply("splice10", ref, RATE, np.random.default_rng(6), (host, RATE))
    span = out.spans[0]
    assert same(at(out.wave, span.query_start_s + 1, span.length_s - 2),
                at(ref, span.parent_start_s + 1, span.length_s - 2))
    assert same(at(out.wave, 0, 3), at(host, 0, 3))  # before the splice it is the host
    with pytest.raises(ValueError, match="partner"):
        tr.apply("splice10", ref, RATE, np.random.default_rng(6))


def test_a_mix_keeps_the_reference_under_the_host() -> None:
    ref, host = noise(30, 7), noise(60, 8)
    out = tr.apply("mix_m6", ref, RATE, np.random.default_rng(0), (host, RATE))
    assert len(out.wave) == len(host) and out.spans[0].length_s == 30.0
    assert np.max(np.abs(out.wave)) <= 0.97 + 1e-6


def test_speed_changes_the_length_and_says_by_how_much() -> None:
    wave = noise(20, 9)
    out = tr.apply("speed_up5", wave, RATE, np.random.default_rng(0))
    assert len(out.wave) == pytest.approx(len(wave) / 1.05, abs=2)
    assert out.spans[0].time_scale == pytest.approx(1 / 1.05)


def test_the_low_pass_removes_what_is_above_it() -> None:
    wave = noise(10, 10)
    out = tr.apply("lowpass4k", wave, RATE, np.random.default_rng(0)).wave
    spectrum = np.abs(np.fft.rfft(out))
    freqs = np.fft.rfftfreq(len(out), 1 / RATE)
    assert spectrum[freqs > 6000].mean() < 0.05 * spectrum[freqs < 2000].mean()


def test_mp3_round_trip_keeps_the_length_within_a_frame() -> None:
    wave = noise(10, 11)
    out = tr.apply("mp3_64", wave, RATE, np.random.default_rng(0))
    assert abs(len(out.wave) - len(wave)) < 4000 and out.rate == RATE


def test_the_renderer_plays_the_pitch_it_is_given() -> None:
    notes = [render.Note(0.0, 1.0, 69, 1.0)]  # A4 = 440 Hz
    for variant, expected in ((render.Variant("organ"), 440.0),
                              (render.Variant("organ", semitones=12), 880.0)):
        out = render.render(notes, variant)
        freqs = np.fft.rfftfreq(len(out), 1 / RATE)
        assert freqs[int(np.argmax(np.abs(np.fft.rfft(out))))] == pytest.approx(expected, abs=3)
    slow = render.render(notes, render.Variant("pluck", tempo=0.5))
    assert len(slow) > len(render.render(notes, render.Variant("pluck")))


def test_every_cover_variant_is_known_to_the_renderer() -> None:
    for variant in render.VARIANTS.values():
        assert variant.instrument in render.INSTRUMENTS


def test_pick_takes_the_asked_number_per_partition_in_a_stable_order() -> None:
    pool = [parent(f"fma-{n}", f"fma:{n}") for n in range(300)]
    first = syn.pick(pool, (5, 7), 0, "x")
    assert first == syn.pick(pool, (5, 7), 0, "x")
    assert [i.partition for i in first].count("dev") == 5
    assert [i.partition for i in first].count("heldout") == 7
    assert first != syn.pick(pool, (5, 7), 1, "x")


def test_remix_segments_are_where_the_manifest_says(tmp_path: Path) -> None:
    pytest.importorskip("librosa")
    ref, host_wave = parent("fma-1"), noise(100, 13)
    host = parent("fma-2", "fma:2", role="query")
    wave = noise(100, 12)
    items = syn.make_remixes(ref, wave, host, host_wave, 0, tmp_path)
    assert {i.synthetic.variant for i in items} == {"cutup", "cutup_tempo", "cutup_mix"}
    cutup = next(i for i in items if i.synthetic.variant == "cutup")
    audio, rate = sf.read(tmp_path / cutup.audio.ref, dtype="float32")
    assert rate == RATE and len(cutup.synthetic.segments) == syn.CUTS
    for seg in cutup.synthetic.segments:
        assert same(at(audio, seg.query_start_s + 0.1, seg.length_s - 0.2),
                    at(wave, seg.parent_start_s + 0.1, seg.length_s - 0.2))
    tempo = next(i for i in items if i.synthetic.variant == "cutup_tempo")
    assert {s.time_scale for s in tempo.synthetic.segments} == {1.087, 0.9259}
    mixed = next(i for i in items if i.synthetic.variant == "cutup_mix")
    assert mixed.synthetic.parents == ["fma-1", "fma-2"] and "SYNTHETIC" in mixed.attribution
    assert all(i.partition == ref.partition and i.role == "query" for i in items)
    assert all(i.is_ai is False and i.source == "synthetic" for i in items)


def test_partly_ai_tracks_hold_the_ai_audio_where_the_manifest_says(tmp_path: Path) -> None:
    host = parent("fma-3", "fma:3", role="query")
    ai = parent("suno-1", "suno:k", source="suno_cc", role="query", is_ai=True,
                ai_tool="Suno v5", partition=host.partition)
    human, ai_wave = noise(80, 14), noise(80, 15)
    items = syn.make_partly_ai(host, human, ai, ai_wave, 0, tmp_path)
    assert [i.synthetic.variant for i in items] == [*syn.SECTIONS, "layer_m6"]
    for item in items[:3]:
        audio, _ = sf.read(tmp_path / item.audio.ref, dtype="float32")
        ai_seg = next(s for s in item.synthetic.segments if s.parent == "suno-1")
        share = item.synthetic.params["ai_share"]
        assert ai_seg.length_s == pytest.approx(share * 60, abs=0.01)
        inside = (ai_seg.query_start_s + 0.2, ai_seg.length_s - 0.4)
        ai_part = at(ai_wave, ai_seg.parent_start_s + 0.2, ai_seg.length_s - 0.4)
        assert same(at(audio, *inside), ai_part)  # same shape, the loudness was matched
        assert item.synthetic.params["ai_tool"] == "Suno v5"
        assert all(i.is_ai is False and i.ai_tool is None for i in items)
    assert items[-1].synthetic.params["mode"] == "layer"


def test_a_synthetic_item_needs_its_details_and_known_parents() -> None:
    details = Synthetic(kind="cover", variant="organ", parents=["fma-1"], tools="t")
    with pytest.raises(ValidationError, match="synthetic details"):
        parent("syn-1", source="synthetic")
    with pytest.raises(ValidationError, match="synthetic details"):
        parent("fma-9", synthetic=details)
    made = parent("syn-1", source="synthetic", role="query", synthetic=details)
    base = dict(created=date(2026, 12, 16), seed=0, sources={}, relations=[])
    with pytest.raises(ValidationError, match="unknown parent"):
        Manifest(items=[made], **base)
    assert Manifest(items=[parent("fma-1"), made], **base).by_id()["syn-1"].synthetic


def test_cases_for_synthetic_items_have_a_known_answer_and_stay_out_of_the_rest() -> None:
    ref = parent("fma-1")
    ai = parent("suno-1", "suno:k", source="suno_cc", role="query", is_ai=True, ai_tool="Suno v5")

    def made(kind: str, variant: str, parents: list[str]) -> SetItem:
        details = Synthetic(kind=kind, variant=variant, parents=parents, tools="t")
        return parent(f"syn-{kind}-{variant}", source="synthetic", role="query",
                      synthetic=details)

    items = [ref, ai, made("cover", "organ", ["fma-1"]), made("remix", "cutup", ["fma-1"]),
             made("partly_ai", "section25", ["fma-1", "suno-1"])]
    manifest = Manifest(created=date(2026, 12, 16), seed=0, sources={}, items=items, relations=[])
    listed = cases.build_cases(manifest, 0)
    by_kind: dict[str, list] = {}
    for case in listed:
        by_kind.setdefault(case.kind, []).append(case)
    assert [(c.query, c.expected) for c in by_kind["cover_synth"]] == [("syn-cover-organ", "fma-1")]
    assert [c.expected for c in by_kind["remix_synth"]] == ["fma-1"]
    assert [(c.transform, c.expected) for c in by_kind["partly_ai_synth"]] == [
        ("", "ai_part"), ("pack_like", "ai_part")]
    for kind in ("negative", "f_human", "f_human_codec", "exact_copy"):
        assert all(not c.query.startswith("syn-") for c in by_kind.get(kind, []))
    assert len({c.case_id for c in listed}) == len(listed)
