"""find_similar with a fake embedder: validation, top-3, sorting, license + url, only verified
references. Needs soundfile and scipy (audio extra); the real model is not used."""

import io
from pathlib import Path

import chromadb
import numpy as np
import pytest

sf = pytest.importorskip("soundfile")
pytest.importorskip("scipy")

from music_rights_agent.audio.bands import band_of  # noqa: E402
from music_rights_agent.audio.refs import load_refs, searchable  # noqa: E402
from music_rights_agent.audio.similarity import find_similar  # noqa: E402
from music_rights_agent.audio.validation import AudioValidationError  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402
from music_rights_agent.schemas.audio import AUDIO_NOTE, AudioSimilarity  # noqa: E402

REFS_DIR = Path(__file__).resolve().parents[2] / "data" / "audio_refs"
SETTINGS = Settings(_env_file=None)


@pytest.fixture(scope="module")
def refs():
    return load_refs(REFS_DIR)


@pytest.fixture
def client(tmp_path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(tmp_path / "chroma"))


def wav_bytes(seconds: float = 12) -> bytes:
    wave = (0.3 * np.sin(2 * np.pi * 440 * np.arange(int(seconds * 16_000)) / 16_000))
    buffer = io.BytesIO()
    sf.write(buffer, wave.astype(np.float32), 16_000, format="WAV")
    return buffer.getvalue()


def embedder_returning(vector: np.ndarray):
    return lambda wave, rate: vector  # the fake: ignores the audio


def search(embedder, refs, client, k: int) -> AudioSimilarity:
    return find_similar(
        wav_bytes(), k, embedder=embedder, refs=refs, client=client, settings=SETTINGS
    )


def row_of(refs, track_id: str) -> int:
    return next(i for i, t in enumerate(refs.manifest.tracks) if t.id == track_id)


def test_top_three_hits_are_sorted_and_carry_license_and_url(refs, client) -> None:
    searched = searchable(refs.manifest)
    row, track = searched[4]
    fake = embedder_returning(refs.embeddings[row])

    result = search(fake, refs, client, k=3)

    assert isinstance(result, AudioSimilarity) and len(result.hits) == 3
    assert result.hits[0].title == track.title and result.hits[0].score == 1.0
    assert [h.score for h in result.hits] == sorted((h.score for h in result.hits), reverse=True)
    for hit in result.hits:
        assert hit.license and hit.url.startswith("http") and hit.artist
        assert hit.score == round(hit.score, 2)  # two decimals


def test_every_hit_has_a_band_from_the_settings_and_top_band_is_the_best_ones(
    refs, client
) -> None:
    row, _ = searchable(refs.manifest)[4]
    fake = embedder_returning(refs.embeddings[row])

    result = search(fake, refs, client, k=5)

    assert result.hits[0].score == 1.0 and result.top_band == "high"
    assert result.top_band == result.hits[0].band
    for hit in result.hits:
        assert hit.band == band_of(hit.score, SETTINGS)


def test_only_verified_references_are_searched_and_counted(refs, client) -> None:
    unverified = [t for t in refs.manifest.of_role("reference") if not t.verified]
    row = row_of(refs, unverified[0].id) if unverified else 0
    fake = embedder_returning(refs.embeddings[row])

    result = search(fake, refs, client, k=30)

    assert result.reference_count == len(searchable(refs.manifest))
    assert len(result.hits) == result.reference_count
    assert {h.title for h in result.hits}.isdisjoint({t.title for t in unverified})


def test_the_result_is_a_hint_with_a_fixed_note_and_the_model_name(refs, client) -> None:
    fake = embedder_returning(refs.embeddings[0])

    result = search(fake, refs, client, k=3)

    assert result.note == AUDIO_NOTE and result.model == "laion/clap-htsat-unfused"
    assert "not evidence of copying" in result.note and "Not legal advice" in result.note
    assert "copied" not in result.model_dump_json().lower()
    keys = {"hits", "model", "reference_count", "top_band", "note", "collection"}
    assert set(result.model_dump()) == keys  # bands, but no verdict


def test_an_invalid_upload_is_rejected_before_the_embedder_runs(refs, client) -> None:
    def must_not_run(wave, rate):
        raise AssertionError("the embedder ran for an invalid upload")

    with pytest.raises(AudioValidationError) as error:
        find_similar(b"not audio " * 50, embedder=must_not_run, refs=refs, client=client,
                     settings=SETTINGS)

    assert error.value.code == "unsupported_format"
